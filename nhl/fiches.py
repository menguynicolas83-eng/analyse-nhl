"""Fiches des joueurs : saison en cours et 10 derniers matchs joués."""
from collections import defaultdict

PHOTO = "https://assets.nhle.com/mugs/nhl/{season}/{team}/{id}.png"


def vs(g, team):
    """Match vu du côté d'une équipe : [date, adversaire, à domicile, buts pour, buts contre, V/P]."""
    h = g["home"] == team
    f, a = (g["hf"], g["af"]) if h else (g["af"], g["hf"])
    return [g["date"][5:], g["away"] if h else g["home"], int(h), f, a, "V" if g["homewin"] == h else "P"]


def build(games, skaters, rosters, known, season):
    """{id: fiche}. Patineur : s = [matchs, buts, passes, tirs, points en avantage numérique, secondes/match] ;
    log = [vs..., secondes, buts, passes, tirs]. Gardien : s = [matchs, départs, victoires, tirs reçus, buts] ;
    log = [vs..., tirs reçus, buts]."""
    now = [g for g in games if g["season"] == season and g["type"] == 2]
    sk, gk = defaultdict(list), defaultdict(list)
    for g in now:
        for r in skaters.get(g["id"], []):
            sk[r["playerId"]].append((g, r))
        for pid, ga, sa in g["goalies"]:
            gk[pid].append((g, ga, sa))
    out = {}
    for team, grp in rosters.items():
        info = {p["id"]: p for v in grp.values() for p in v}
        keepers = {p["id"] for p in grp["goalies"]}
        for i, name in known[team].items():
            p = info.get(i, {})
            c = dict(n=name, t=team, num=p.get("sweaterNumber"), pos=p.get("positionCode"))
            url = p.get("headshot")
            if url and url.startswith("https://assets.nhle.com/") and url != PHOTO.format(season=season, team=team, id=i):
                c["ph"] = url
            if i in keepers:
                L = gk[i]
                starts = [(g, "home" if g["hgoalie"] == i else "away") for g, _, _ in L if i in (g["hgoalie"], g["agoalie"])]
                c["s"] = [len(L), len(starts), sum(g["homewin"] == (s == "home") for g, s in starts), sum(x[2] for x in L), sum(x[1] for x in L)]
                c["log"] = [vs(g, team) + [int(sa), ga] for g, ga, sa in L[-10:][::-1]]
            else:
                L = sk[i]
                t = lambda k: sum(r[k] or 0 for _, r in L)
                c["pos"] = c["pos"] or (L[-1][1]["positionCode"] if L else None)
                c["s"] = [len(L), t("goals"), t("assists"), t("shots"), t("ppPoints"), round(t("timeOnIcePerGame") / len(L)) if L else 0]
                c["log"] = [vs(g, r["teamAbbrev"]) + [round(r["timeOnIcePerGame"] or 0), r["goals"], r["assists"], r["shots"]] for g, r in L[-10:][::-1]]
            out[i] = c
    return out
