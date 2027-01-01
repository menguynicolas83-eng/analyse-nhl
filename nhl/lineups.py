"""Compositions : force de l'alignement, lignes réelles du dernier match, style de jeu."""
import csv, unicodedata
from collections import Counter, defaultdict
from .model import Players


def pos(r):
    return "D" if r["positionCode"] == "D" else "F"


class Strength:
    """Force offensive des joueurs alignés, comparée à l'alignement habituel de l'équipe."""

    def __init__(self):
        self.players, self.avg = Players(), {}

    def total(self, people):
        return sum(sum(self.players.rates(i, p)) for i, p in people)

    def ratio(self, team, people):
        return self.total(people) / self.avg[team] if team in self.avg else 1.0

    def update(self, g, rows):
        for t in (g["home"], g["away"]):
            x = self.total([(r["playerId"], pos(r)) for r in rows if r["teamAbbrev"] == t])
            if x:
                self.avg[t] = self.avg[t] * 0.94 + x * 0.06 if t in self.avg else x
        for r in rows:
            self.players.update(r["playerId"], pos(r), r["goals"], r["assists"], r["shots"], r.get("timeOnIcePerGame"))


def annotate(games, skaters):
    """Ajoute à chaque match hl / al, calculés avant la mise à jour du match."""
    s = Strength()
    for g in games:
        rows = skaters.get(g["id"], [])
        for t, k in ((g["home"], "hl"), (g["away"], "al")):
            people = [(r["playerId"], pos(r)) for r in rows if r["teamAbbrev"] == t]
            g[k] = s.ratio(t, people) if people else 1.0
        s.update(g, rows)
    return s


def sec(x):
    m, s = x.split(":")
    return int(m) * 60 + int(s)


def lines(shifts, team, position):
    """Trios, paires et première unité d'avantage numérique d'après les présences sur la glace.

    position : {joueur: 'F' | 'D' | 'G'} pour les deux équipes.
    """
    ice = defaultdict(lambda: (set(), set()))
    for s in shifts:
        if s["typeCode"] != 517 or not s["duration"] or not s["endTime"] or s["playerId"] not in position:
            continue
        if position[s["playerId"]] == "G" or s["period"] > 3:
            continue
        base = (s["period"] - 1) * 1200
        for t in range(base + sec(s["startTime"]), base + sec(s["endTime"])):
            ice[t][s["teamAbbrev"] != team].add(s["playerId"])
    trio, pair, pp = Counter(), Counter(), Counter()
    for us, them in ice.values():
        f = frozenset(i for i in us if position[i] == "F")
        b = us - f
        if len(us) == 5 and len(them) == 5:
            if len(f) == 3:
                trio[f] += 1
                pair[frozenset(b)] += 1
        elif len(us) == 5 and len(them) == 4:
            pp[frozenset(us)] += 1

    def pick(c, n):
        out, used = [], set()
        for k, _ in c.most_common():
            if not k & used and len(out) < n:
                out.append(list(k))
                used |= k
        return out
    return dict(f=pick(trio, 4), d=pick(pair, 3), pp=pick(pp, 1))


def project(last, squad, unavailable, seen):
    """12 attaquants et 6 défenseurs probables : dernier alignement, moins les absents, plus les remplaçants.

    squad : {joueur: poste} ; seen : {joueur: indice du dernier match, plus grand = plus récent}.
    Rend (alignés, appelés en renfort).
    """
    team = [i for i in last if i in squad and i not in unavailable]
    extra = []
    for p, n in (("F", 12), ("D", 6)):
        bench = sorted((i for i in squad if squad[i] == p and i not in last and i not in unavailable and i in seen),
                       key=lambda i: -seen[i])
        extra += bench[:max(0, n - sum(squad[i] == p for i in team))]
    return team + extra, extra


def plain(name):
    n = unicodedata.normalize("NFKD", name)
    return "".join(c for c in n if c.isalnum()).lower()


def find(name, people):
    """Retrouve un joueur ({id: nom}) malgré les accents et diminutifs ; None si ambigu."""
    same = [i for i, n in people.items() if plain(n) == plain(name)]
    if not same:
        last = [i for i, n in people.items() if plain(n.split()[-1]) == plain(name.split()[-1])]
        same = [i for i in last if people[i][0] == name[0]]  # même initiale exigée
    return same[0] if len(same) == 1 else None


SIDE = {"lw": 0, "ld": 0, "c": 1, "rw": 2, "rd": 2}  # ordre gauche, centre, droite


def from_dfo(combos, people, squad, warn=print):
    """Lignes du jour, absents et incertains à partir d'une page DailyFaceoff.

    squad sert à séparer les homonymes (deux Elias Pettersson à Vancouver).
    """
    unit, out, doubt = defaultdict(list), {}, []
    order = {"ev": 0, "pp": 1, "oi": 2}
    rows = sorted(combos["players"], key=lambda p: (order.get(p["categoryIdentifier"], 3), p["groupIdentifier"],
                                                     SIDE.get(p.get("positionIdentifier"), 1)))
    for p in rows:
        cat, grp = p["categoryIdentifier"], p["groupIdentifier"]
        if cat not in ("ev", "pp", "oi"):
            continue
        used = set(sum(unit.values(), []))
        pool = people
        if cat == "ev" and grp[0] in "fd":
            pool = {i: n for i, n in people.items() if squad.get(i) == grp[0].upper()}
        elif cat == "oi":
            pool = {i: n for i, n in people.items() if i not in used}
        elif cat == "pp":
            pool = {i: n for i, n in people.items() if i in used} or people
        i = find(p["name"], pool)
        if i is None and cat == "oi":
            out[p["name"]] = p["injuryStatus"] or "ir"  # pas encore joué cette saison : nom seul
            continue
        if i is None and cat == "ev" and grp[0] in "fd":  # défenseur aligné en attaque, ou l'inverse
            i = find(p["name"], {k: n for k, n in people.items() if k in squad and k not in used})
        if i is None and cat == "ev" and grp[0] in "fd":
            gone = find(p["name"], {k: n for k, n in people.items() if k not in squad})
            if gone:  # encore dans les lignes, mais retiré de l'effectif officiel (suspension, renvoi...)
                out[gone] = "retiré"
                continue
        if i is None:
            warn(f"{combos['teamAbbreviation']} : {p['name']} ({grp}) absent de l'effectif NHL")
            continue
        if cat == "oi" or p["injuryStatus"] in ("ir", "out"):
            out[i] = p["injuryStatus"] or "ir"
        else:
            unit[grp].append(i)
            if (p["gameTimeDecision"] or p["injuryStatus"]) and i not in doubt:
                doubt.append(i)
    ln = dict(f=[unit[k] for k in ("f1", "f2", "f3", "f4") if unit[k]], d=[unit[k] for k in ("d1", "d2", "d3") if unit[k]],
              pp=[unit[k] for k in ("pp1", "pp2") if unit[k]])
    return ln, {i: v for i, v in out.items() if i not in sum(ln["f"] + ln["d"], [])}, doubt


STYLE = dict(shots="shotAttemptsFor", xf="xGoalsFor", xa="xGoalsAgainst", against="shotAttemptsAgainst",
             hd="highDangerShotsFor", hits="hitsFor")


def styles(path, season):
    """Rang de chaque équipe (1 = le plus élevé) sur ce qui définit son style."""
    tot, n = defaultdict(Counter), Counter()
    with open(path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["situation"] == "all" and int(r["season"]) == season // 10000 and r["gameId"][4:6] == "02":
                t = r["playerTeam"].replace(".", "")
                t = {"TB": "TBL", "NJ": "NJD", "LA": "LAK", "SJ": "SJS"}.get(t, t)
                n[t] += 1
                for k, c in STYLE.items():
                    tot[t][k] += float(r[c])
    val = {t: dict(pace=(v["shots"] + v["against"]) / n[t], volume=v["shots"] / n[t], quality=v["xf"] / v["shots"] * 100,
                   attack=v["xf"] / n[t], defence=v["xa"] / n[t], hits=v["hits"] / n[t]) for t, v in tot.items()}
    return {t: {k: dict(v=x, r=1 + sum(o[k] > x for o in val.values())) for k, x in v.items()} for t, v in val.items()}
