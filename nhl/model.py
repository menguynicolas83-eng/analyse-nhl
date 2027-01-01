"""Modèle de prévision NHL (bibliothèque standard uniquement).

Principe : on parcourt les matchs dans l'ordre chronologique. Chaque prévision
n'utilise que les matchs déjà joués, ce qui rend le test sur le passé honnête.
"""
import math
from collections import defaultdict
from datetime import date

PARAMS = dict(
    half_life=40.0,   # matchs après lesquels un résultat pèse moitié moins
    k_team=2.0,      # prudence : matchs "moyens" ajoutés à chaque équipe
    carry=0.15,        # part de l'historique gardée d'une saison à l'autre
    w_goals=0.25, w_shots=0.4, w_xg=0.5,
    k_goalie=4000.0,  # prudence sur les gardiens (en tirs)
    home=1.03,        # avantage de la glace (x buts à domicile, / à l'extérieur)
    b2b_att=0.92, b2b_def=1.08,  # match la veille
    trend=0.001,      # vitesse d'adaptation à la moyenne de buts de la ligue
    lineup_att=0.25, lineup_def=0.25,  # poids des joueurs absents ou de retour
    spread=1.0,       # <1 : resserre l'écart estimé entre les deux équipes
)
MAXG = 13


def d(s):
    return date.fromisoformat(s[:10])


def poisson(lam):
    out = [math.exp(-lam)]
    for k in range(1, MAXG):
        out.append(out[-1] * lam / k)
    return out


def markets(lh, la, margins=(1.0, 1.0, 1.0, 1.0)):
    """Probabilités de tous les marchés pour des buts attendus en 60 minutes."""
    ph, pa = poisson(lh), poisson(la)
    m = [[ph[i] * pa[j] * margins[min(abs(i - j), 3)] for j in range(MAXG)] for i in range(MAXG)]
    s = sum(map(sum, m))
    hw = aw = tie = h15 = a15 = btts = 0.0
    tot, th, ta = defaultdict(float), defaultdict(float), defaultdict(float)
    ties = []
    for i in range(MAXG):
        for j in range(MAXG):
            p = m[i][j] / s
            if i and j:
                btts += p
            if i == j:
                tie += p
                ties.append((i, p))
                tot[2 * i + 1] += p  # le but vainqueur compte dans le total
            else:
                tot[i + j] += p
                th[i] += p
                ta[j] += p
                if i > j:
                    hw += p
                    h15 += p * (i - j >= 2)
                else:
                    aw += p
                    a15 += p * (j - i >= 2)
    # prolongation à 3 contre 3 puis tirs au but : l'écart de niveau y compte moins
    ot = 0.5 + 0.4 * (hw / (hw + aw) - 0.5)
    for i, p in ties:
        th[i + 1] += p * ot
        th[i] += p * (1 - ot)
        ta[i + 1] += p * (1 - ot)
        ta[i] += p * ot
    over = lambda t, line: sum(p for k, p in t.items() if k > line)
    return dict(
        home=hw + tie * ot, away=aw + tie * (1 - ot),
        reg_home=hw, reg_draw=tie, reg_away=aw,
        home_m15=h15, away_m15=a15, btts=btts,
        over={str(l): over(tot, l) for l in (4.5, 5.5, 6.5, 7.5)},
        home_over={str(l): over(th, l) for l in (1.5, 2.5, 3.5)},
        away_over={str(l): over(ta, l) for l in (1.5, 2.5, 3.5)},
        totals=[tot[k] for k in range(13)],
        exp_total=lh + la + tie,
    )


class State:
    def __init__(self, params=None):
        self.p = {**PARAMS, **(params or {})}
        self.decay = 0.5 ** (1 / self.p["half_life"])
        self.att = defaultdict(lambda: [0.0, 0.0])
        self.dfn = defaultdict(lambda: [0.0, 0.0])
        self.goalie = defaultdict(lambda: [0.0, 0.0])  # buts, tirs
        self.last = {}
        self.mu, self.shots, self.xg = 3.0, 30.0, 3.0  # moyennes de ligue par équipe
        self.season = None
        # Le hockey produit plus de nuls et d'écarts de 2+ (cage vide) que la loi
        # de Poisson : on compare en continu les écarts réels aux écarts prévus.
        self.m_exp, self.m_obs = [200.0] * 4, [200.0] * 4

    def margins(self):
        return tuple(o / e for o, e in zip(self.m_obs, self.m_exp))

    def markets(self, lh, la):
        return markets(lh, la, self.margins())

    def rating(self, table, t):
        num, den = table[t]
        k = self.p["k_team"]
        return (num + k) / (den + k)

    def goalie_factor(self, gid):
        """>1 : encaisse plus que la moyenne ; <1 : meilleur que la moyenne."""
        if gid is None:
            return 1.0
        ga, sa = self.goalie[gid]
        lg, k = self.mu / self.shots, self.p["k_goalie"]
        return (ga + k * lg) / (sa + k) / lg

    def b2b(self, t, day):
        return t in self.last and (d(day) - self.last[t]).days == 1

    def lambdas(self, h, a, day, gh=None, ga=None, hl=1.0, al=1.0):
        p = self.p
        lh = self.mu * p["home"] * self.rating(self.att, h) * self.rating(self.dfn, a) * self.goalie_factor(ga)
        la = self.mu / p["home"] * self.rating(self.att, a) * self.rating(self.dfn, h) * self.goalie_factor(gh)
        if self.b2b(h, day):
            lh, la = lh * p["b2b_att"], la * p["b2b_def"]
        if self.b2b(a, day):
            la, lh = la * p["b2b_att"], lh * p["b2b_def"]
        lh *= hl ** p["lineup_att"] * al ** -p["lineup_def"]
        la *= al ** p["lineup_att"] * hl ** -p["lineup_def"]
        mid, half = math.sqrt(lh * la), math.sqrt(lh / la) ** p["spread"]
        return mid * half, mid / half

    def signal(self, goals, shots, xg, gf):
        """Production offensive en 'équivalent buts', corrigée du gardien adverse."""
        p = self.p
        parts = [(p["w_goals"], goals / gf), (p["w_shots"], shots * self.mu / self.shots)]
        if xg is not None:
            parts.append((p["w_xg"], xg * self.mu / self.xg))
        return sum(w * v for w, v in parts) / sum(w for w, _ in parts)

    def update(self, g):
        p = self.p
        if self.season and g["season"] != self.season:
            for t in (self.att, self.dfn):
                for v in t.values():
                    v[0] *= p["carry"]
                    v[1] *= p["carry"]
        self.season = g["season"]
        h, a = g["home"], g["away"]
        lh, la = self.lambdas(h, a, g["date"], g.get("hgoalie"), g.get("agoalie"), g.get("hl", 1.0), g.get("al", 1.0))
        ph, pa = poisson(lh), poisson(la)
        for k in range(4):
            self.m_exp[k] *= 0.9993
            self.m_obs[k] *= 0.9993
        for i in range(MAXG):
            for j in range(MAXG):
                self.m_exp[min(abs(i - j), 3)] += ph[i] * pa[j]
        self.m_obs[min(abs(g["hg"] - g["ag"]), 3)] += 1
        ah, aa = self.rating(self.att, h), self.rating(self.att, a)
        dh, da = self.rating(self.dfn, h), self.rating(self.dfn, a)
        sh = self.signal(g["hg"], g["hs"], g.get("hxg"), self.goalie_factor(g.get("agoalie"))) / p["home"]
        sa = self.signal(g["ag"], g["as"], g.get("axg"), self.goalie_factor(g.get("hgoalie"))) * p["home"]
        for table, t, val, opp in ((self.att, h, sh, da), (self.dfn, a, sh, ah),
                                   (self.att, a, sa, dh), (self.dfn, h, sa, aa)):
            v = table[t]
            v[0] = v[0] * self.decay + val / (self.mu * opp)
            v[1] = v[1] * self.decay + 1
        for gid, ga, s in g.get("goalies", []):
            v = self.goalie[gid]
            v[0] = v[0] * 0.995 + ga
            v[1] = v[1] * 0.995 + s
        e = p["trend"]
        self.mu += e * ((g["hg"] + g["ag"]) / 2 - self.mu)
        self.shots += e * ((g["hs"] + g["as"]) / 2 - self.shots)
        if g.get("hxg") is not None:
            self.xg += e * ((g["hxg"] + g["axg"]) / 2 - self.xg)
        self.last[h] = self.last[a] = d(g["date"])


class Players:
    """Taux de buts et de passes par match, ramenés vers la moyenne du poste."""
    HALF, K_SHOTS, K_GP, K_SH = 80.0, 4.0, 5.0, 80.0
    RECENT, LEAST = 5.0, 8.0
    # effet sur les buts et les passes de : temps de jeu, hausse du power play, part du power play, tirs (réglé sur 2023-2025)
    ROLE = ((-.043, .726, .317, .249, .257), (-.020, .895, .596, .111, .096))

    def __init__(self, **k):
        for n, x in k.items():
            setattr(self, n, x)
        self.decay = 0.5 ** (1 / self.HALF)
        self.v = defaultdict(lambda: dict(n=0.0, g=0.0, a=0.0, s=0.0))
        self.use = {}  # joueur -> (moyennes récentes, moyennes habituelles) : [temps hors power play, part du power play, tirs, poids]
        self.lg = {p: dict(n=500.0, g=n[0] * 500, a=n[1] * 500, s=n[2] * 500)
                   for p, n in dict(F=(.21, .29, 1.75), D=(.07, .28, 1.3)).items()}

    def rates(self, pid, pos):
        v, L = self.v[pid], self.lg[pos]
        shots = (v["s"] + self.K_SHOTS * L["s"] / L["n"]) / (v["n"] + self.K_SHOTS)
        sh = (v["g"] + self.K_SH * L["g"] / L["s"]) / (v["s"] + self.K_SH)
        ast = (v["a"] + self.K_GP * L["a"] / L["n"]) / (v["n"] + self.K_GP)
        return shots * sh, ast

    def role(self, pid):
        """Rôle récent et habituel : ([temps hors power play, part du power play, tirs], [idem]), ou None si trop peu de matchs."""
        r, l = self.use.get(pid, (None, None))
        return ([x / r[3] for x in r[:3]], [x / l[3] for x in l[:3]]) if l and l[3] >= self.LEAST and l[0] else None

    def now(self, pid, pos):
        """Taux du prochain match, selon le rôle récent. rates() seul sert à la force de l'équipe, réglée sans lui."""
        base, u = self.rates(pid, pos), self.role(pid)
        if not u:
            return base
        (ev, pp, sh), (ev0, pp0, sh0) = u
        f = (1, math.log(min(2, max(.5, ev / ev0))), pp - pp0, pp - .25, math.log(min(3, max(.3, (sh + .5) / (sh0 + .5)))))
        return tuple(x * math.exp(sum(c * v for c, v in zip(w, f))) for x, w in zip(base, self.ROLE))

    def feed(self, r):
        """Ajoute un match (ligne des statistiques officielles)."""
        pid, pp = r["playerId"], r.get("ppTimeOnIce") or 0
        x = ((r.get("timeOnIcePerGame") or 0) - pp, r.get("ppTimeOnIcePctPerGame") or 0, r["shots"], 1)
        old = self.use.get(pid, ((0,) * 4, (0,) * 4))
        self.use[pid] = tuple([v * d + y for v, y in zip(o, x)] for o, d in zip(old, (0.5 ** (1 / self.RECENT), self.decay)))
        self.update(pid, "D" if r["positionCode"] == "D" else "F", r["goals"], r["assists"], r["shots"])

    def update(self, pid, pos, g, a, s):
        for t, dec in ((self.v[pid], self.decay), (self.lg[pos], 0.99995)):
            for k, x in (("n", 1), ("g", g), ("a", a), ("s", s)):
                t[k] = t[k] * dec + x


def at_least_one(rate):
    return 1 - math.exp(-rate)
