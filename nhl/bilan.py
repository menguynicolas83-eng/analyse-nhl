"""Bilan des conseils : enregistrés avant le match, figés au coup d'envoi, jugés sur le résultat officiel.

conseils() reproduit la fonction tips() de web/template.html : garder les deux identiques.
"""
import json, math
from collections import defaultdict
from datetime import date, datetime

TYPES = ["Résultat", "Over / under", "Pointeur", "Passeur", "Buteur", "Value fun"]
# « Value fun » : joueur en série, absent des autres conseils, avec une belle cote (chances de 20 à 50 %)
SERIE = [("Pointeur", 5, "au moins un point", lambda x: x["g"] + x["a"]), ("Passeur", 4, "passe décisive", lambda x: x["a"]),
         ("Buteur", 3, "but", lambda x: x["g"])]


def series(rows):
    """Matchs de suite, jusqu'au dernier, avec : point, passe, but. rows : du plus ancien au plus récent."""
    out = []
    for f in (lambda r: r["goals"] + r["assists"], lambda r: r["assists"], lambda r: r["goals"]):
        n = 0
        for r in reversed(rows):
            if not f(r):
                break
            n += 1
        out.append(n)
    return out


def value(players, taken):
    """Série la plus improbable (chances ** longueur) ; taken : {type: joueur déjà conseillé}."""
    best = None
    for j, (t, least, what, f) in enumerate(SERIE):
        for x in players:
            n, p = x["streak"][j], 1 - math.exp(-f(x))
            if n >= least and 0.2 <= p <= 0.5 and taken.get(t) != x["id"] and (best is None or p ** n < best[0]):
                best = (p ** n, dict(t="Value fun", k=t, b=f"{x['name']}, {what}", key=x["id"], p=p, l=1))
    return best and best[1]


def conseils(g):
    m, out = g["combos"]["00"], []
    side = "home" if m["home"] >= 0.5 else "away"
    p = max(m["home"], m["away"])
    if p >= 0.6:
        out.append(dict(t="Résultat", b=f"Victoire : {g[side]['name']}", key=side, p=p, l=3 if p >= 0.65 else 2))
    o55, o65 = m["over"]["5.5"], m["over"]["6.5"]
    if o65 >= 0.48:
        k, p, l = "over5.5", o55, 2
    elif o65 <= 0.42:
        k, p, l = "under6.5", 1 - o65, 2
    elif o55 >= 0.5:
        k, p, l = "over5.5", o55, 1
    else:
        k, p, l = "under5.5", 1 - o55, 1
    out.append(dict(t="Over / under", b=("Plus de " if k[0] == "o" else "Moins de ") + k[-3:].replace(".", ",") + " buts", key=k, p=p, l=l))
    players = [x for x in g["players"] if not x["out"]]
    for t, f in (("Pointeur", lambda x: x["g"] + x["a"]), ("Passeur", lambda x: x["a"]), ("Buteur", lambda x: x["g"])):
        if players:
            x = max(players, key=f)
            p = 1 - math.exp(-f(x))
            out.append(dict(t=t, b=x["name"], key=x["id"], p=p, l=3 if p >= 0.6 else 2 if p >= 0.45 else 1))
    v = value(players, {c["t"]: c["key"] for c in out})
    if v:
        out.append(v)
    for c in out:
        c.update(id=g["id"], day=g["day"], m=f"{g['away']['abbr']} – {g['home']['abbr']}", p=round(c["p"], 4), res=None)
        o = g["odds"].get(c["key"]) if isinstance(c["key"], str) else None
        if o:
            c["odd"] = o
    return out


def juger(c, g, rows):
    """1 = réussi, 0 = raté, 'annulé' = joueur non aligné."""
    if c["t"] == "Résultat":
        return int(g["homewin"] == (c["key"] == "home"))
    if c["t"] == "Over / under":
        total, line = g["hg"] + g["ag"] + g["extra"], float(c["key"][-3:])
        return int(total > line if c["key"].startswith("over") else total < line)
    r = next((r for r in rows if r["playerId"] == c["key"]), None)
    if r is None:
        return "annulé"
    return int({"Pointeur": r["goals"] + r["assists"], "Passeur": r["assists"], "Buteur": r["goals"]}[c.get("k", c["t"])] > 0)


def update(book, shown, games, skaters, now):
    """book : liste des conseils. Remplace ceux des matchs à venir, juge ceux des matchs terminés."""
    future = {g["id"]: g for g in shown if not g["live"] and datetime.fromisoformat(g["start"].replace("Z", "+00:00")) > now}
    old = defaultdict(dict)
    for c in book:
        if c["id"] in future:
            old[c["id"]][c["t"]] = c
    book = [c for c in book if c["id"] not in future]
    for i, g in future.items():
        new = conseils(g)
        log = old[i].get("Over / under", {}).get("log", [])  # ce conseil existe toujours : il porte l'historique
        now_ = {c["t"]: c for c in new}
        for t in TYPES if old[i] else ():
            a, b = old[i].get(t), now_.get(t)
            if t == "Value fun" and not a:
                continue  # un bonus qui apparaît n'est pas un conseil modifié
            if (a and (a["key"], a.get("k"))) != (b and (b["key"], b.get("k"))):
                none = "Match trop serré" if t == "Résultat" else "aucun conseil"
                log = log + [dict(t=t, old=a["b"] if a else none, new=b["b"] if b else none, at=now.isoformat(timespec="minutes"))]
        if log:
            now_["Over / under"]["log"] = log[-8:]
        book += new
    final = {g["id"]: g for g in games}
    for c in book:
        g = final.get(c["id"])
        rows = skaters.get(c["id"], [])
        if c["res"] is None and g and len(rows) >= 30:
            c["res"] = juger(c, g, rows)
            c["score"] = f"{g['af']}-{g['hf']}"
        elif c["res"] is None and (now.date() - date.fromisoformat(c["day"])).days > 4:
            c["res"] = "annulé"  # match reporté
    return sorted(book, key=lambda c: (c["day"], c["id"], TYPES.index(c["t"])))


def changements(book):
    return {c["id"]: c["log"] for c in book if c.get("log")}


def resume(book):
    """Chiffres affichés : par type, puis par niveau de confiance."""
    done = [c for c in book if c["res"] in (0, 1)]

    def line(name, x):
        o = [c for c in x if c.get("odd")]
        return dict(name=name, n=len(x), ok=sum(c["res"] for c in x), exp=round(sum(c["p"] for c in x) / len(x), 4) if x else None,
                    bets=len(o), gain=round(sum(10 * (c["odd"] - 1) if c["res"] else -10 for c in o), 2))
    return dict(types=[line(t, [c for c in done if c["t"] == t]) for t in TYPES],
                levels=[line(n, [c for c in done if c["l"] == l and c["t"] != "Value fun"]) for l, n in ((3, "Solide"), (2, "Moyen"), (1, "Risqué"))],
                matches=len({c["id"] for c in done}), waiting=len({c["id"] for c in book if c["res"] is None}),
                since=min((c["day"] for c in book), default=None),
                last=[{k: c.get(k) for k in ("day", "m", "t", "b", "p", "l", "res", "score", "odd")} for c in done[::-1][:60]])
