"""Construit l'appli : python3 -m nhl.build  ->  public/index.html"""
import json, sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from . import backtest, bilan, combis, facts, fetch, fiches, lineups
from .model import State, d

ROOT = Path(__file__).resolve().parent.parent
SEASONS = [20222023, 20232024, 20242025, 20252026, 20262027]
BOOK, COMBIS = ROOT / "bilan.json", ROOT / "combis.json"
DAYS = 3  # nombre de journées de matchs affichées


def guess_goalie(starts, b2b, avail=None):
    """Gardien probable : le plus utilisé sur 10 matchs ; on alterne si match la veille."""
    seq = [g for g in starts[-10:] if avail is None or g in avail]
    if not seq:
        return None
    order = [g for g, _ in Counter(reversed(seq)).most_common()]
    if b2b and len(order) > 1 and starts[-1] == order[0]:
        return order[1]
    return order[0]


def goalie_guess_rate(games, season):
    starts, last, ok = defaultdict(list), {}, []
    for g in games:
        if g["season"] != season:
            continue
        for t, k in ((g["home"], "hgoalie"), (g["away"], "agoalie")):
            if len(starts[t]) >= 10:
                ok.append(guess_goalie(starts[t], (d(g["date"]) - last[t]).days == 1) == g[k])
            starts[t].append(g[k])
            last[t] = d(g["date"])
    return sum(ok) / len(ok) if ok else None


def side(g, t):
    """Match vu du côté d'une équipe : f = pour, a = contre."""
    h = g["home"] == t
    f, a = ("h", "a") if h else ("a", "h")
    win = g["homewin"] == h
    return dict(home=h, win=win, extra=g["extra"], gf=g[f + "f"], ga=g[a + "f"], sf=g[f + "s"], sa=g[a + "s"],
                xf=g[f + "xg"], xa=g[a + "xg"], pp=g[f + "pp"], pk=g[a + "pp"], date=g["date"])


def team_stats(rows, at_home):
    n = len(rows)
    avg = lambda k, r=rows: sum(x[k] for x in r) / max(1, len(r))
    pts = lambda r: sum(2 if x["win"] else int(x["extra"]) for x in r) / max(1, 2 * len(r))
    ppg, ppo = (sum(x["pp"][i] for x in rows) for i in (0, 1))
    pkg, pko = (sum(x["pk"][i] for x in rows) for i in (0, 1))
    xr = [x for x in rows if x["xf"] is not None]
    xf, xa = sum(x["xf"] for x in xr), sum(x["xa"] for x in xr)
    return dict(n=n, rec=f"{sum(x['win'] for x in rows)}-{sum(not x['win'] and not x['extra'] for x in rows)}-{sum(not x['win'] and x['extra'] for x in rows)}",
                pts10=pts(rows[-10:]), gf=avg("gf"), ga=avg("ga"), sf=avg("sf"), sa=avg("sa"),
                xgp=xf / (xf + xa) if xf else None, pp=ppg / ppo if ppo else None, pk=1 - pkg / pko if pko else None,
                place=pts([x for x in rows if x["home"] == at_home]),
                form=[("V" if x["win"] else "P") for x in rows[-5:]])


def decimal(v):
    return round(1 + (v / 100 if v > 0 else 100 / -v), 2)


def odds_now():
    """Cotes DraftKings relayées par la NHL ; facultatives."""
    try:
        j = fetch.web("partner-game/US/now")
    except Exception as e:
        print("Cotes indisponibles :", e, file=sys.stderr)
        return {}, None
    out = {}
    for g in j.get("games", []):
        o = {}
        for s, k in (("homeTeam", "home"), ("awayTeam", "away")):
            for x in g[s].get("odds", []):
                q, desc = x.get("qualifier") or "", x["description"]
                v = x.get("value")
                if not v:
                    continue
                if desc == "MONEY_LINE_2_WAY":
                    o[k] = decimal(v)
                elif desc == "MONEY_LINE_3_WAY":
                    o["reg_draw" if q == "Draw" else "reg_" + k] = decimal(v)
                elif desc == "OVER_UNDER" and q[:1] in "OU":
                    o[("over" if q[0] == "O" else "under") + q[1:]] = decimal(v)
                elif desc == "PUCK_LINE":
                    o[k + q] = decimal(v)
        out[g["gameId"]] = o
    return out, j.get("lastUpdatedUTC")


def rnd(x):
    if isinstance(x, float):
        return round(x, 4)
    if isinstance(x, dict):
        return {k: rnd(v) for k, v in x.items()}
    return [rnd(v) for v in x] if isinstance(x, (list, tuple)) else x


def build():
    fetch.CACHE.mkdir(exist_ok=True)
    if not BOOK.exists() and "--nouveau-bilan" not in sys.argv:
        sys.exit("bilan.json manque : le récupérer dans l'historique du dépôt (ne pas repartir de zéro). "
                 "Pour un vrai premier lancement : --nouveau-bilan")
    now = datetime.now(timezone.utc)
    today = now.astimezone(ZoneInfo("America/New_York")).date()  # date sportive NHL
    games, skaters, names = fetch.load(SEASONS, today)
    strength = lineups.annotate(games, skaters)
    pl = strength.players
    st, hist, starts = State(), defaultdict(list), defaultdict(list)
    log, played, duels = defaultdict(list), {}, defaultdict(list)
    cur = SEASONS[-1]
    for g in games:
        st.update(g)
        for r in skaters.get(g["id"], []):
            duels[r["playerId"], g["away"] if r["teamAbbrev"] == g["home"] else g["home"]].append(r)
            if g["season"] == cur:
                log[r["playerId"]].append(r)
        if g["season"] == cur:
            played[g["home"]] = played[g["away"]] = g["id"]
            for t, k in ((g["home"], "hgoalie"), (g["away"], "agoalie")):
                hist[t].append(side(g, t))
                starts[t].append(g[k])
    sched = [(w["date"], x) for w in fetch.web("schedule/now")["gameWeek"] for x in w["games"]
             if x["gameType"] in (2, 3) and x["gameState"] in ("FUT", "PRE", "LIVE", "CRIT") and w["date"] >= str(today)]
    keep = sorted({day for day, _ in sched})[:DAYS]
    odds, odds_at = odds_now()
    style = lineups.styles(fetch.CACHE / "moneypuck.csv", cur)
    if set(style) != set(hist):
        raise RuntimeError(f"Équipes différentes entre NHL et MoneyPuck : {set(style) ^ set(hist)}")
    seen = {p: L[-1]["gameId"] for p, L in log.items()}
    ice = {}  # équipe -> (joueurs du dernier match, lignes)

    def last_lineup(t):
        gid = played[t]
        rows = skaters[gid]
        where = {r["playerId"]: lineups.pos(r) for r in rows}
        try:
            ln = lineups.lines(fetch.shifts(gid), t, where)
        except Exception as e:
            print("Lignes indisponibles", t, e, file=sys.stderr)
            ln = dict(f=[], d=[], pp=[])
        return [r["playerId"] for r in rows if r["teamAbbrev"] == t], ln
    rosters, out, already, met = {}, [], set(), set()
    teams = {x[k]["abbrev"] for day, x in sched if day in keep for k in ("homeTeam", "awayTeam")}
    with ThreadPoolExecutor(5) as pool:
        rosters = dict(zip(sorted(teams), pool.map(lambda t: fetch.web(f"roster/{t}/current"), sorted(teams))))
        ids = [p["id"] for v in rosters.values() for grp in v.values() for p in grp]
        cards = dict(zip(ids, pool.map(fetch.player_card, ids)))
    nick = {x[k]["abbrev"]: x[k]["commonName"]["default"] for _, x in sched for k in ("homeTeam", "awayTeam")}
    people = {t: {p["id"]: f"{p['firstName']['default']} {p['lastName']['default']}" for v in rosters[t].values() for p in v} for t in teams}

    # les blessés de longue durée quittent l'effectif officiel : on les retrouve par leurs matchs
    known = {t: dict(v) for t, v in people.items()}
    for i, L in log.items():
        if L[-1]["teamAbbrev"] in known and not any(i in v for v in people.values()):
            known[L[-1]["teamAbbrev"]][i] = L[-1]["skaterFullName"]

    def safe(fn, what, empty):
        try:
            return fn()
        except Exception as e:
            print(f"DailyFaceoff, {what} : {e!r}", file=sys.stderr)
            return empty
    announced = {day: safe(lambda: fetch.announced_goalies(day), f"gardiens {day}", {}) for day in keep}
    slugs = safe(lambda: [t["slug"] for t in fetch.dfo("teams/boston-bruins/line-combinations")["nhlTeams"]], "équipes", [])
    today_lines = {}
    with ThreadPoolExecutor(3) as pool:  # peu de requêtes à la fois
        def one(t):
            slug = next((x for x in slugs if lineups.plain(x).endswith(lineups.plain(nick[t]))), None)
            return safe(lambda: lineups.from_dfo(fetch.dfo(f"teams/{slug}/line-combinations")["combinations"], known[t],
                                                  {p["id"]: "D" if grp == "defensemen" else "F" for grp in ("forwards", "defensemen") for p in rosters[t][grp]}), f"lignes {t}", None)
        today_lines = dict(zip(sorted(teams), pool.map(one, sorted(teams))))
    for day, x in sched:
        if day not in keep:
            continue
        ha = {"home": x["homeTeam"], "away": x["awayTeam"]}
        rec, gl, squad, team, new, ratio = {}, {}, {}, {}, {}, {}
        away = lambda i: any(v and i in v[1] for v in today_lines.values())
        for k, t in ha.items():
            ab = t["abbrev"]
            keepers = [p["id"] for p in rosters[ab]["goalies"] if not away(p["id"])]
            b2b = st.b2b(ab, day)
            told, status = announced[day].get(ab, (None, None))
            told = told and lineups.find(told, {i: people[ab][i] for i in keepers})
            g0 = told or guess_goalie(starts[ab], b2b, keepers) or (keepers[0] if keepers else None)
            cnt = Counter(starts[ab])
            order = sorted(keepers, key=lambda i: (i != g0, -cnt[i]))[:3]
            nm = {p["id"]: f"{p['firstName']['default']} {p['lastName']['default']}" for p in rosters[ab]["goalies"]}
            gl[k] = [dict(id=i, name=nm[i], starts=cnt[i], factor=st.goalie_factor(i)) for i in order]
            dl = today_lines[ab]
            fresh = bool(dl and len(sum(dl[0]["f"], [])) >= 11 and len(sum(dl[0]["d"], [])) >= 5)
            ice[ab] = ice.get(ab) or ((sum(dl[0]["f"] + dl[0]["d"], []), dl[0]) if fresh else last_lineup(ab))
            squad[k] = {p["id"]: "D" if grp == "defensemen" else "F" for grp in ("forwards", "defensemen") for p in rosters[ab][grp]}
            full = {p["id"]: f"{p['firstName']['default']} {p['lastName']['default']}" for v in rosters[ab].values() for p in v}
            team[k], new[k] = lineups.project(ice[ab][0], squad[k], {i for i in squad[k] if away(i)}, seen)
            ratio[k] = strength.ratio(ab, [(i, squad[k][i]) for i in team[k]])
            ln = ice[ab][1]
            out_ = [dict(id=i if isinstance(i, int) else None, name=known[ab].get(i, i), why=v, goalie=any(i == p["id"] for p in rosters[ab]["goalies"]), gp=len(log.get(i, [])),
                         pts=sum(z["goals"] + z["assists"] for z in log.get(i, [])))
                    for i, v in (dl[1] if dl else {}).items()]
            rec[k] = dict(lines=ln, absent=[i for i in sum(ln["f"] + ln["d"] + ln["pp"], []) if i not in team[k]], fresh=fresh, doubt=[full[i] for i in (dl[2] if dl else [])], gstatus=status if told else None, injured=sorted(out_, key=lambda z: -z["pts"]), extra=[full[i] for i in new[k]], strength=ratio[k],
                          style=style[ab], pen=sum(x["pk"][1] for x in hist[ab]) / len(hist[ab]),
                          abbr=ab, name=t["commonName"]["default"], city=t["placeName"]["default"],
                          rest=(d(day) - st.last[ab]).days if ab in st.last else None,
                          goalies=gl[k], **team_stats(hist[ab], k == "home"))
        h, a = rec["home"]["abbr"], rec["away"]["abbr"]
        combos, base = {}, None
        for i, gh in enumerate(gl["home"] or [dict(id=None)]):
            for j, ga in enumerate(gl["away"] or [dict(id=None)]):
                lam = st.lambdas(h, a, day, gh["id"], ga["id"], ratio["home"], ratio["away"])
                base = base or lam
                combos[f"{i}{j}"] = dict(lh=lam[0], la=lam[1], **st.markets(*lam))
        players, notes, vs = [], [], []
        for k, o in (("home", "away"), ("away", "home")):
            t, rival, first = rec[k]["abbr"], (rec[o]["city"], rec[o]["name"]), rec[k]["abbr"] not in already
            notes += facts.team_facts(rec[k]["name"], hist[t], first)
            for i in team[k]:
                p = next(p for grp in ("forwards", "defensemen") for p in rosters[t][grp] if p["id"] == i)
                notes += facts.player_facts(f"{p['firstName']['default']} {p['lastName']['default']}", cards[i], log.get(i, []), rival, first)
                if frozenset((h, a)) not in met:  # sinon le total aura pu changer d'ici là
                    vs += facts.versus(people[t][i], duels.get((i, rec[o]["abbr"]), []), rival)
            for p in gl[k][:2]:
                notes += facts.goalie_facts(p["name"], cards[p["id"]], rival, first)
        already |= {h, a}
        met.add(frozenset((h, a)))
        for k, t, lam in (("home", h, base[0]), ("away", a, base[1])):
            c = lam / (st.mu * st.rating(st.att, t))
            for grp in ("forwards", "defensemen"):
                for p in rosters[t][grp]:
                    L = log.get(p["id"], [])
                    if len(L) < 5 or away(p["id"]):
                        continue
                    pos = "D" if grp == "defensemen" else "F"
                    g_, a_ = pl.now(p["id"], pos)
                    s = lambda q, r: sum(z[q] or 0 for z in r)
                    unit = ice[t][1]["pp"]
                    up = bilan.hausse(pl, p["id"], pos, L, not rec[k]["fresh"] or not unit or p["id"] in sum(unit, []))
                    players.append(dict(id=p["id"],
                        name=f"{p['firstName']['default']} {p['lastName']['default']}", side=k, pos=pos, streak=bilan.series(L), up=up, role=up and sum(pl.role(p["id"]), []), rise=bool(up) and bilan.monte(pl, p["id"]),
                        g=g_ * c, a=a_ * c, gp=len(L), sg=s("goals", L), sa=s("assists", L), pp=s("ppPoints", L),
                        g10=s("goals", L[-10:]), a10=s("assists", L[-10:]), s10=s("shots", L[-10:]) / len(L[-10:]),
                        toi=s("timeOnIcePerGame", L[-10:]) / len(L[-10:]) / 60, out=p["id"] not in team[k], pp1=p["id"] in sum(ice[t][1]["pp"][:1], [])))
        out.append(dict(id=x["id"], day=day, start=x["startTimeUTC"], live=x["gameState"] in ("LIVE", "CRIT"),
                        home=rec["home"], away=rec["away"], combos=combos, players=players, facts=facts.best(notes) + facts.best(vs, 2), special=facts.special(x), odds=odds.get(x["id"], {})))
        # pour les journées suivantes : ces équipes auront joué ce jour-là
        for k, t in (("home", h), ("away", a)):
            st.last[t] = d(day)
            if gl[k]:
                starts[t].append(gl[k][0]["id"])
    sheets = fiches.build(games, skaters, rosters, known, cur)
    ev = backtest.evaluate(games)
    pe = backtest.evaluate_players(games, skaters)
    data = rnd(dict(updated=now.isoformat(timespec="minutes"), odds_at=odds_at, last=games[-1]["date"], games=out, season=cur, sheets=sheets,
                    test=dict(team=ev, players=pe, goalie=goalie_guess_rate(games, cur), history=len(games))))
    book = bilan.update(json.loads(BOOK.read_text()) if BOOK.exists() else [], data["games"], games, skaters, now)
    BOOK.write_text("[\n" + ",\n".join(json.dumps(c, ensure_ascii=False) for c in book) + "\n]\n")
    data["bilan"] = bilan.resume(book)
    combi = combis.update(json.loads(COMBIS.read_text()) if COMBIS.exists() else [], data["games"], games, skaters, now)
    COMBIS.write_text("[\n" + ",\n".join(json.dumps(c, ensure_ascii=False) for c in combi) + "\n]\n")
    data["combis"] = combis.resume(combi)
    moved = bilan.changements(book)
    for g in data["games"]:
        g["changes"] = moved.get(g["id"], [])
    js = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    html = (ROOT / "web" / "template.html").read_text().replace("__DATA__", js)
    (ROOT / "public" / "index.html").write_text(html)
    print(f"{len(out)} matchs, {len(html) // 1024} Ko, dernier match pris en compte : {data['last']}, gardien deviné : {data['test']['goalie']:.0%}")
    r = data["bilan"]
    print(f"Bilan : {sum(t['ok'] for t in r['types'])} conseils réussis sur {sum(t['n'] for t in r['types'])}, {r['matches']} matchs jugés, {r['waiting']} en attente")

    for c in data["combis"]["now"]:
        print(f"Combiné {c['kind']} {c['day']} ({c['p']:.0%}) : " + " + ".join(f"{x['b']} [{x['m']}]" for x in c["legs"]) + (" (modifié)" if c["log"] else ""))
    print("Combinés jugés : " + ", ".join(f"{x['kind']} {x['ok']} sur {x['n']}" for x in data["combis"]["score"]))

if __name__ == "__main__":
    build()
