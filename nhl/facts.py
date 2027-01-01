"""Faits marquants d'un match. Rien n'est inventé : pas de fait, pas de ligne."""


OLD_CLUB = 100  # un ancien club n'est signalé qu'au-delà de ce nombre de matchs


def pl(n, w):
    return f"{n} {w}{'s' if n > 1 else ''}"


def next_step(total, step, reach):
    """Prochain palier s'il est à portée en un match."""
    left = step - total % step
    return (total + left, left) if left <= reach else None


def streak(log, ok):
    n = 0
    for r in reversed(log):
        if not ok(r):
            break
        n += 1
    return n


def same_club(name, rival):
    """rival : (ville, nom). Les Coyotes de l'Arizona ne comptent pas comme Utah."""
    return name.startswith("Utah") if rival[0] == "Utah" else name.endswith(" " + rival[1])


def player_facts(name, card, log, rival, first):
    """first : premier match à venir de l'équipe ; ensuite les totaux auront pu changer."""
    out = []
    car = ((card.get("careerTotals") or {}).get("regularSeason")) or {}
    G, A, P, N = (car.get(k) or 0 for k in ("goals", "assists", "points", "gamesPlayed"))
    if first:
        for total, step, reach, word, least in ((G, 100, 2, "but", 50), (A, 100, 2, "passe", 50), (P, 100, 3, "point", 50)):
            s = total >= least and next_step(total, step, reach)
            if s:
                out.append((90 + s[0] / 100 - 6 * s[1], f"{name} est à {pl(s[1], word)} de {'sa' if word == 'passe' else 'son'} {s[0]}e {word} en carrière."))
        if G == 0 and N >= 5:
            out.append((40, f"{name} cherche toujours son premier but en NHL après {N} matchs."))
        if N + 1 in (100, 500) or (N + 1) % 500 == 0 or (N + 1 > 1000 and (N + 1) % 100 == 0):
            out.append((95, f"{name} peut disputer son {N + 1}e match en NHL."))
        g, p = sum(r["goals"] for r in log), sum(r["goals"] + r["assists"] for r in log)
        for v, marks, reach, word in ((g, (20, 30, 40, 50, 60), 2, "but"), (p, (50, 100, 150), 3, "point")):
            for m in marks:
                if 0 < m - v <= reach:
                    out.append((84 + m / 10 - 5 * (m - v), f"{name} est à {pl(m - v, word)} de la barre des {m} {word}s cette saison."))
        sg, sp = streak(log, lambda r: r["goals"]), streak(log, lambda r: r["goals"] + r["assists"])
        if sg >= 3:
            out.append((78 + sg, f"{name} a marqué lors de ses {sg} derniers matchs."))
        elif sp >= 6:
            out.append((68 + sp, f"{name} a inscrit au moins un point lors de ses {sp} derniers matchs."))
    old = [s for s in card.get("seasonTotals", []) if s.get("leagueAbbrev") == "NHL" and s.get("gameTypeId") == 2
           and same_club(s["teamName"]["default"], rival)]
    n = sum(s.get("gamesPlayed") or 0 for s in old)
    if n > OLD_CLUB:
        out.append((60 + min(n, 600) / 20, f"{name} retrouve son ancien club, {rival[0]} {rival[1]}, avec qui il a joué {n} matchs."))
    return out


def versus(name, rows, rival):
    """Réussite d'un joueur lors de ses 10 derniers matchs face à cet adversaire (6 au minimum). Ne sert pas aux calculs."""
    rows = rows[-10:]
    n = len(rows)
    if n < 6:
        return []
    g, a = sum(r["goals"] for r in rows), sum(r["assists"] for r in rows)
    kg, kp = sum(r["goals"] > 0 for r in rows), sum(r["goals"] + r["assists"] > 0 for r in rows)
    end = lambda k: f"{'chacun' if k == n else k} de ses {n} derniers matchs contre {rival[0]} {rival[1]}"
    if kg / n >= .5:
        return [(1.5 * kg / n + g / 100, f"{name} a marqué lors de {end(kg)} ({pl(g, 'but')}).")]
    if kp / n >= .8:
        total = " et ".join(pl(v, w) for v, w in ((g, "but"), (a, "passe")) if v)
        return [(kp / n + (g + a) / 100, f"{name} a pointé lors de {end(kp)} ({total}).")]
    return []


def goalie_facts(name, card, rival, first):
    out = []
    car = ((card.get("careerTotals") or {}).get("regularSeason")) or {}
    w = car.get("wins") or 0
    if first and w >= 90 and (w + 1) % 100 == 0:
        out.append((93, f"{name} peut signer sa {w + 1}e victoire en carrière s'il est titulaire."))
    n = sum(s.get("gamesPlayed") or 0 for s in card.get("seasonTotals", []) if s.get("leagueAbbrev") == "NHL"
            and s.get("gameTypeId") == 2 and same_club(s["teamName"]["default"], rival))
    if n > OLD_CLUB:
        out.append((62 + min(n, 300) / 15, f"{name} (gardien) retrouve son ancien club, {rival[0]} {rival[1]}, avec qui il a joué {n} matchs."))
    return out


def team_facts(name, rows, first):
    if not rows or not first:
        return []
    win = rows[-1]["win"]
    n = streak(rows, lambda r: r["win"] == win)
    return [(65 + 2 * n, f"{name} : {n} {'victoires' if win else 'défaites'} de suite.")] if n >= 4 else []


ROOF = ("AT&T Stadium",)  # stades à toit ouvrable : pas forcément à ciel ouvert


def special(x):
    """Match hors d'une patinoire habituelle, d'après le calendrier officiel : {tag, text}, ou None."""
    name = ((x.get("specialEvent") or {}).get("name") or {}).get("default", "")
    place = (x.get("venue") or {}).get("default", "")
    event = next((e for e in ("Winter Classic", "Heritage Classic", "Stadium Series") if e in name), None)
    if event and place in ROOF:
        return dict(tag="Match en stade", text=f"{event}, au {place} : grand stade à toit ouvrable, pas une patinoire habituelle.")
    if event:
        return dict(tag="Match en plein air", text=f"{event}, au {place} : match en extérieur. Le froid, le vent, la pluie ou le soleil peuvent changer la glace et le jeu.")
    if x.get("neutralSite"):
        return dict(tag="Terrain neutre", text=f"{name + ', ' if name else ''}{place} : aucune des deux équipes ne joue dans sa patinoire.")
    return None


def best(facts, n=5):
    return [t for _, t in sorted(set(facts), key=lambda x: -x[0])[:n]]
