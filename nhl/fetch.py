"""Téléchargement et mise en cache des données publiques (NHL, MoneyPuck)."""
import csv, json, re, time, urllib.parse, urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

STATS = "https://api.nhle.com/stats/rest/en/"
WEB = "https://api-web.nhle.com/v1/"
MONEYPUCK = "https://moneypuck.com/moneypuck/playerData/careers/gameByGame/all_teams.csv"
CACHE = Path(__file__).resolve().parent.parent / "data"
PAGE = 100


def get(url, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "analyse-hockey/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception as e:
            code = getattr(e, "code", None)
            if i == tries - 1 or (code and 400 <= code < 500 and code != 429):
                raise
            time.sleep(2 ** (i + 1))


def web(path):
    return json.loads(get(WEB + path))


def stats(report, a, b, kind):
    """Toutes les lignes d'un rapport, match par match ; vérifie le total annoncé.

    L'API de la NHL n'accepte que cet ordre de paramètres et de filtres.
    """
    who = "teamId" if report.startswith("team/") else "playerId"
    sort = json.dumps([{"property": k, "direction": "ASC"} for k in ("gameDate", "gameId", who)], separators=(",", ":"))
    expr = f'gameDate<="{b} 23:59:59" and gameDate>="{a}" and gameTypeId={kind}'
    rows = []
    while True:
        j = json.loads(get(f"{STATS}{report}?isAggregate=false&isGame=true&sort={urllib.parse.quote(sort)}"
                           f"&start={len(rows)}&limit={PAGE}&cayenneExp={urllib.parse.quote(expr)}"))
        rows += j["data"]
        if not j["data"] or len(rows) >= j["total"]:
            break
    if len({(r["gameId"], r[who]) for r in rows}) != j["total"]:
        raise RuntimeError(f"{report} {a}: {len(rows)} lignes reçues sur {j['total']}")
    return rows


def cached(name, final, fn):
    f = CACHE / f"{name}.json"
    if final and f.exists():
        return json.loads(f.read_text())
    v = fn()
    if final:
        f.write_text(json.dumps(v, separators=(",", ":")))
    return v


def months(season, today):
    """Tranches mensuelles d'une saison ; une tranche finie depuis 4 jours est figée."""
    y = season // 10000
    cur = date(y, 9, 1)
    while cur <= min(date(y + 1, 7, 31), today):
        nxt = (cur.replace(day=1) + timedelta(days=32)).replace(day=1)
        yield cur, nxt - timedelta(days=1), nxt + timedelta(days=4) < today
        cur = nxt


def dfo(path):
    """Données d'une page publique de DailyFaceoff (autorisée par son robots.txt)."""
    html = get("https://www.dailyfaceoff.com/" + path).decode("utf-8")
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    return json.loads(m[1])["props"]["pageProps"]


def announced_goalies(day):
    """{équipe: (nom du gardien, statut)} ; statut : Confirmed, Likely, Unconfirmed ou None."""
    j = dfo(f"starting-goalies/{day}")
    if j["date"][:10] != day:
        return {}
    return {g[s + "TeamAbbreviation"]: (g[s + "GoalieName"], g[s + "NewsStrengthName"])
            for g in j["data"] for s in ("home", "away") if g[s + "GoalieName"]}


def player_card(pid):
    """Totaux de carrière et anciens clubs (fiche officielle du joueur)."""
    j = web(f"player/{pid}/landing")
    return {k: j.get(k) for k in ("careerTotals", "seasonTotals")}


def shifts(game):
    q = f"{STATS}shiftcharts?cayenneExp=gameId={game}"
    return cached(f"shifts-{game}", True, lambda: json.loads(get(q))["data"])


KEEP = {
    "team/summary": "gameId gameDate homeRoad opponentTeamAbbrev goalsFor goalsAgainst shotsForPerGame wins winsInRegulation winsInShootout",
    "team/powerplay": "gameId homeRoad ppOpportunities powerPlayGoalsFor",
    "goalie/summary": "gameId playerId goalieFullName teamAbbrev gamesStarted shotsAgainst goalsAgainst",
    "skater/summary": "gameId playerId skaterFullName teamAbbrev positionCode goals assists shots timeOnIcePerGame ppPoints",
    "skater/powerplay": "gameId playerId ppTimeOnIce ppTimeOnIcePctPerGame",
}


def by_month(pool, report, season, today):
    """Lance le téléchargement d'une saison ; rend une fonction qui attend le résultat."""
    def job(a, b, final, kind):
        def fn():
            return [{k: r[k] for k in KEEP[report].split()} for r in stats(report, a, b, kind)]
        return cached(f"{report.replace('/', '-')}-{a:%Y-%m}-{kind}", final, fn)
    jobs = [pool.submit(job, a, b, fin, kind) for a, b, fin in months(season, today)
            for kind in ((2, 3) if a.month in (4, 5, 6) else (3,) if a.month in (7, 8) else (2,))]
    return lambda: [r for j in jobs for r in j.result()]


def xg_by_game(first_season):
    f = CACHE / "moneypuck.csv"
    if not f.exists() or time.time() - f.stat().st_mtime > 6 * 3600:
        f.write_bytes(get(MONEYPUCK))
    out = {}
    with f.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["situation"] == "all" and int(r["season"]) >= first_season // 10000:
                out[(int(r["gameId"]), r["home_or_away"] == "HOME")] = float(r["xGoalsFor"])
    return out


def load(seasons, today):
    xg = xg_by_game(seasons[0])
    games, skaters = [], defaultdict(list)
    with ThreadPoolExecutor(5) as pool:
        jobs = {(s, rep): by_month(pool, rep, s, today) for s in seasons for rep in KEEP}
        data = {k: j() for k, j in jobs.items()}
    for s in seasons:
        team, goalies = {}, defaultdict(list)
        for rep in ("team/summary", "team/powerplay"):
            for r in data[s, rep]:
                team.setdefault((r["gameId"], r["homeRoad"] == "H"), {}).update(r)
        for r in data[s, "goalie/summary"]:
            goalies[r["gameId"]].append(r)
        pp = {(r["gameId"], r["playerId"]): r for r in data[s, "skater/powerplay"]}
        for r in data[s, "skater/summary"]:
            r.update(pp.get((r["gameId"], r["playerId"]), {}))
            skaters[r["gameId"]].append(r)
        for i in {i for i, _ in team}:
            th, ta = team.get((i, True)), team.get((i, False))
            if not th or not ta or th["wins"] + ta["wins"] != 1:
                continue  # match incomplet ou pas encore validé
            h, a = ta["opponentTeamAbbrev"], th["opponentTeamAbbrev"]
            extra = not (th["winsInRegulation"] or ta["winsInRegulation"])
            low = min(th["goalsFor"], ta["goalsFor"])
            hg, ag = (low, low) if extra else (th["goalsFor"], ta["goalsFor"])
            st = {r["teamAbbrev"]: r["playerId"] for r in goalies[i] if r["gamesStarted"]}
            games.append(dict(
                id=i, date=th["gameDate"][:10], season=s, type=i // 10000 % 100, home=h, away=a,
                hg=hg, ag=ag, extra=extra, homewin=bool(th["wins"]),
                hf=hg + (extra and bool(th["wins"])), af=ag + (extra and bool(ta["wins"])),
                hs=th["shotsForPerGame"], **{"as": ta["shotsForPerGame"]},
                hpp=(th.get("powerPlayGoalsFor") or 0, th.get("ppOpportunities") or 0),
                app=(ta.get("powerPlayGoalsFor") or 0, ta.get("ppOpportunities") or 0),
                hxg=xg.get((i, True)) if (i, False) in xg else None,
                axg=xg.get((i, False)) if (i, True) in xg else None,
                hgoalie=st.get(h), agoalie=st.get(a),
                goalies=[(r["playerId"], r["goalsAgainst"], r["shotsAgainst"]) for r in goalies[i]],
            ))
    names = {r["playerId"]: r["goalieFullName"] for (s, rep), rows in data.items() if rep == "goalie/summary" for r in rows}
    games.sort(key=lambda g: (g["date"], g["id"]))
    return games, skaters, names
