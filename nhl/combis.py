"""Combinés du jour : un « safe » et un « fun », tirés des conseils, conservés dans combis.json.

Un seul match par sélection : les chances peuvent donc se multiplier. Proposés la veille, fixés le jour même
(seule une absence ou une nette baisse des chances les change), figés au début du premier match concerné.
"""
import copy, math
from datetime import date, datetime
from itertools import product
from zoneinfo import ZoneInfo

from . import bilan

KINDS = ["safe", "fun"]
LEAST, TOTAL, DROP = 0.62, 0.5, 0.06  # safe : minimum par sélection, minimum du combiné à trois ; baisse qui oblige à changer
WHAT = {t: (what, f) for t, _, what, f in bilan.VALUE}


def start(x):
    return datetime.fromisoformat(x["start"].replace("Z", "+00:00"))


def legs(g):
    """Les conseils d'un match, prêts à être combinés."""
    out = []
    for c in bilan.conseils(g):
        x = {k: c[k] for k in ("id", "m", "t", "k", "b", "key", "p", "odd") if k in c}
        out.append(dict(x, b=f"{c['b']}, {WHAT[c['t']][0]}" if c["t"] in WHAT else c["b"], start=g["start"], res=None))
    return out


def proba(x):
    return math.prod(c["p"] for c in x)


def best(*pools):
    """Meilleur assemblage avec une sélection par groupe, toutes de matchs différents."""
    ok = [x for x in product(*pools) if len({c["id"] for c in x}) == len(x)]
    return list(max(ok, key=proba)) if ok else None


def safe(pool):
    """Les deux sélections les plus sûres, et une troisième si le tout garde au moins une chance sur deux."""
    top = {}
    for c in sorted(pool, key=lambda c: -c["p"]):
        if c["t"] not in ("Buteur", "Value fun") and c["p"] >= LEAST:
            top.setdefault(c["id"], c)
    x = list(top.values())[:3]
    return x if len(x) == 3 and proba(x) >= TOTAL else x[:2] if len(x) > 1 else None


def fun(pool, taken=()):
    """Un « Value fun », un buteur et une sélection plus calme, sans reprendre celles du safe."""
    pool = [c for c in pool if (c["id"], c["key"]) not in taken]
    of = lambda *t: [c for c in pool if c["t"] in t]
    goal, calm = of("Buteur"), of("Passeur", "Résultat", "Over / under")
    return best(of("Value fun"), goal, calm) or best(goal, goal, calm) or best(of("Value fun"), goal) or best(goal, goal)


def again(c, g):
    """La même sélection avec ses chances du moment, ou None si le joueur est absent."""
    m, k = g["combos"]["00"], c.get("k", c["t"])
    if k in WHAT:
        x = next((x for x in g["players"] if x["id"] == c["key"] and not x["out"]), None)
        p = x and 1 - math.exp(-WHAT[k][1](x))
    elif k == "Résultat":
        p = m[c["key"]]
    else:
        o = m["over"][c["key"][-3:]]
        p = o if c["key"].startswith("over") else 1 - o
    return p and dict(c, p=round(p, 4))


def new(day, kind, x, now, log=()):
    return dict(day=day, kind=kind, at=now.isoformat(timespec="minutes"), p0=[c["p"] for c in x], legs=x, res=None, log=list(log))


def update(book, shown, games, skaters, now):
    open_ = {g["id"]: g for g in shown if not g["live"] and start(g) > now}
    begun = {g["day"] for g in shown if g["id"] not in open_} | {g["date"] for g in games[-60:]}
    today = now.astimezone(ZoneInfo("Europe/Paris")).date().isoformat()
    target = next((d for d in sorted({g["day"] for g in open_.values()}) if d not in begun), None)
    book = copy.deepcopy(book)
    days = sorted({c["day"] for c in book if c["res"] is None} | ({target} if target else set()))
    for day in days:
        pool = [c for g in open_.values() if g["day"] == day for c in legs(g)]
        taken = ()
        for kind in KINDS:
            old = next((c for c in book if c["day"] == day and c["kind"] == kind), None)
            if old and not all(c["id"] in open_ for c in old["legs"]):
                taken = {(c["id"], c["key"]) for c in old["legs"]}
                continue  # premier match commencé : figé
            log = old["log"] if old else []
            if old and today >= day:
                fresh = [again(c, open_[c["id"]]) for c in old["legs"]]
                if all(c and c["p"] >= p - DROP for c, p in zip(fresh, old["p0"])):
                    old["legs"] = fresh
                    taken = {(c["id"], c["key"]) for c in fresh}
                    continue
                log = log + [dict(at=now.isoformat(timespec="minutes"), old=[c["b"] for c in old["legs"]])]
            elif not old and day != target:
                continue
            x = safe(pool) if kind == "safe" else fun(pool, taken)
            book = [c for c in book if c is not old]
            if x:
                book.append(new(day, kind, x, now, log))
                taken = {(c["id"], c["key"]) for c in x}
    final = {g["id"]: g for g in games}
    for c in book:
        for x in c["legs"] if c["res"] is None else ():
            g, rows = final.get(x["id"]), skaters.get(x["id"], [])
            if x["res"] is None and g and len(rows) >= 30:
                x["res"], x["score"] = bilan.juger(x, g, rows), f"{g['af']}-{g['hf']}"
            elif x["res"] is None and (now.date() - date.fromisoformat(c["day"])).days > 4:
                x["res"] = "annulé"
        r = [x["res"] for x in c["legs"]]
        if c["res"] is None and None not in r:
            c["res"] = "annulé" if set(r) == {"annulé"} else int(0 not in r)
    return sorted(book, key=lambda c: (c["day"], KINDS.index(c["kind"])))


def resume(book):
    """Pour le site : combinés en attente, puis bilan et derniers jugés. Une sélection annulée sort du combiné."""
    out = [dict(c, p=round(proba([x for x in c["legs"] if x["res"] != "annulé"]), 4)) for c in book]
    done = [c for c in out if c["res"] in (0, 1)]
    return dict(now=[c for c in out if c["res"] is None], last=done[::-1][:20],
                score=[dict(kind=k, n=len(x), ok=sum(c["res"] for c in x), exp=round(sum(c["p"] for c in x) / len(x), 4) if x else None)
                       for k in KINDS for x in [[c for c in done if c["kind"] == k]]])
