"""Test sur le passé : chaque match est prédit avec les seules données antérieures."""
import math
from collections import defaultdict
from .model import State, Players, at_least_one, PARAMS

TRAIN, TEST = (20222023, 20232024, 20242025), (20252026, 20262027)
LINES = (4.5, 5.5, 6.5, 7.5)


def ll(p, y):
    p = min(max(p, 1e-9), 1 - 1e-9)
    return -math.log(p if y else 1 - p)


def mean(x):
    x = list(x)
    return sum(x) / len(x)


def walk(games, params, seasons):
    """Les 400 premiers matchs servent seulement à amorcer le modèle."""
    st = State(params)
    for n, g in enumerate(games):
        if g["season"] in seasons and n >= 400:
            yield g, st.lambdas(g["home"], g["away"], g["date"], g["hgoalie"], g["agoalie"], g.get("hl", 1.0), g.get("al", 1.0)), st
        st.update(g)


def score(games, params):
    """Qualité globale (plus bas = mieux) : buts de chaque équipe + vainqueur."""
    s = n = 0
    for g, (lh, la), st in walk(games, params, TRAIN):
        s += lh - g["hg"] * math.log(lh) + la - g["ag"] * math.log(la) + 2 * ll(st.markets(lh, la)["home"], g["homewin"])
        n += 1
    return s / n


def bins(pairs, edges):
    out = []
    for a, b in zip(edges, edges[1:]):
        x = [(p, y) for p, y in pairs if a <= p < b]
        if x:
            out.append(dict(lo=a, hi=b, n=len(x), pred=mean(p for p, _ in x), real=mean(y for _, y in x)))
    return out


def evaluate(games, params=None, seasons=TEST):
    params = {**PARAMS, **(params or {})}
    past = [g for g in games if g["season"] in TRAIN]
    base = dict(home=mean(g["homewin"] for g in past))
    tot = lambda g: g["hg"] + g["ag"] + g["extra"]
    for l in LINES:
        base[l] = mean(tot(g) > l for g in past)
    win, over, cal_h15, dr = [], defaultdict(list), [], []
    bw, bo = [], defaultdict(list)
    for g, (lh, la), st in walk(games, params, seasons):
        m = st.markets(lh, la)
        win.append((m["home"], g["homewin"]))
        bw.append(ll(base["home"], g["homewin"]))
        for l in LINES:
            over[l].append((m["over"][str(l)], tot(g) > l))
            bo[l].append(ll(base[l], tot(g) > l))
        cal_h15 += [(m["home_m15"], g["hg"] - g["ag"] >= 2), (m["away_m15"], g["ag"] - g["hg"] >= 2)]
        dr.append((m["reg_draw"], g["extra"]))
    fav = [(max(p, 1 - p), y if p >= .5 else not y) for p, y in win]
    return dict(
        n=len(win), logloss=mean(ll(*x) for x in win), logloss_base=mean(bw),
        fav_hit=mean(y for _, y in fav), home_rate=mean(y for _, y in win),
        fav_bins=bins(fav, (.5, .55, .6, .65, 1.01)),
        totals={str(l): dict(logloss=mean(ll(*x) for x in over[l]), base=mean(bo[l]),
                             pred=mean(p for p, _ in over[l]), real=mean(y for _, y in over[l])) for l in LINES},
        over65_bins=bins(over[6.5], (0, .36, .4, .44, .48, 1)),
        margin15=bins(cal_h15, (0, .2, .25, .3, .35, .4, 1)),
        draw=dict(pred=mean(p for p, _ in dr), real=mean(y for _, y in dr)),
    )


def evaluate_players(games, skaters, params=None, seasons=TEST, k=None):
    params = {**PARAMS, **(params or {})}
    st, pl = State(params), Players(**(k or {}))
    res, base = defaultdict(list), defaultdict(list)
    top = defaultdict(list)
    for g in games:
        rows = skaters.get(g["id"], [])
        if g["season"] in seasons:
            lh, la = st.lambdas(g["home"], g["away"], g["date"], g["hgoalie"], g["agoalie"], g.get("hl", 1.0), g.get("al", 1.0))
            f = {g["home"]: lh / (st.mu * st.rating(st.att, g["home"])), g["away"]: la / (st.mu * st.rating(st.att, g["away"]))}
            preds = []
            for r in rows:
                pos = "D" if r["positionCode"] == "D" else "F"
                x, a = pl.now(r["playerId"], pos)
                c = f[r["teamAbbrev"]]
                y = dict(goal=r["goals"] > 0, assist=r["assists"] > 0, point=r["goals"] + r["assists"] > 0)
                p = dict(goal=at_least_one(x * c), assist=at_least_one(a * c), point=at_least_one((x + a) * c))
                b = pl.lg[pos]
                lam = dict(goal=b["g"] / b["n"], assist=b["a"] / b["n"], point=(b["g"] + b["a"]) / b["n"])
                for q in y:
                    res[q].append((p[q], y[q]))
                    base[q].append(ll(at_least_one(lam[q]), y[q]))
                preds.append((p, y))
            for q in ("goal", "assist", "point"):
                top[q] += [z[1][q] for z in sorted(preds, key=lambda z: -z[0][q])[:3]]
        st.update(g)
        for r in rows:
            pl.update(r["playerId"], "D" if r["positionCode"] == "D" else "F", r["goals"], r["assists"], r["shots"], r["timeOnIcePerGame"])
    edges = dict(goal=(0, .05, .1, .15, .2, .25, .3, .35, .4, 1), assist=(0, .1, .2, .3, .4, .5, 1), point=(0, .2, .3, .4, .5, .6, .7, 1))
    return {q: dict(n=len(res[q]), logloss=mean(ll(*x) for x in res[q]), base=mean(base[q]),
                    top3=mean(top[q]), all=mean(y for _, y in res[q]), bins=bins(res[q], edges[q])) for q in res}
