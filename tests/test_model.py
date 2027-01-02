import math, random, unittest
from datetime import datetime, timezone
from nhl import bilan, combis, facts, fiches
from nhl.facts import player_facts
from nhl.lineups import find, from_dfo, lines, project
from nhl.model import State, Players, markets, at_least_one


class T(unittest.TestCase):
    def test_probabilities_are_coherent(self):
        m = markets(3.4, 2.6, (1.1, .95, 1, 1))
        self.assertAlmostEqual(m["home"] + m["away"], 1, 6)
        self.assertAlmostEqual(m["reg_home"] + m["reg_draw"] + m["reg_away"], 1, 6)
        self.assertGreater(m["home"], m["away"])
        self.assertLess(m["home_m15"], m["reg_home"])
        o = list(m["over"].values())
        self.assertEqual(o, sorted(o, reverse=True))

    def test_symmetry(self):
        m = markets(3, 3)
        self.assertAlmostEqual(m["home"], .5, 9)

    def test_learns_strong_team_and_goalie(self):
        random.seed(1)
        s = State()
        for i in range(120):
            day = f"2025-{1 + i // 28:02d}-{1 + i % 28:02d}"
            s.update(dict(date=day, season=1, home="A", away="B", hg=random.choice([3, 4, 5]), ag=2,
                          hs=34, **{"as": 26}, goalies=[("ga", 1, 26), ("gb", 5, 34)]))
        lh, la = s.lambdas("A", "B", "2025-09-01")
        self.assertGreater(lh, la)
        self.assertLess(s.goalie_factor("ga"), 1)
        self.assertGreater(s.goalie_factor("gb"), 1)

    def test_player_rates_shrink(self):
        p = Players()
        p.update(1, "F", 3, 0, 4)  # un triplé ne fait pas une star
        g, _ = p.rates(1, "F")
        self.assertLess(g, .5)
        self.assertLess(at_least_one(g), .4)


    def test_missing_players_lower_chances(self):
        s = State()
        full, weak = s.lambdas("A", "B", "2025-09-01"), s.lambdas("A", "B", "2025-09-01", hl=.85)
        self.assertLess(weak[0], full[0])
        self.assertGreater(weak[1], full[1])

    def test_lines_and_projection(self):
        pos = {**{i: "F" for i in range(1, 7)}, **{i: "D" for i in range(7, 11)}, **{i: "F" for i in range(20, 25)}}
        sh = lambda i, t, a, b: dict(typeCode=517, playerId=i, teamAbbrev=t, period=1, startTime=a, endTime=b, duration="00:40")
        x = [sh(i, "A", "00:00", "00:40") for i in (1, 2, 3, 7, 8)] + [sh(i, "A", "00:40", "01:10") for i in (4, 5, 6, 9, 10)]
        x += [sh(i, "B", "00:00", "01:10") for i in range(20, 25)]
        r = lines(x, "A", pos)
        self.assertEqual([set(u) for u in r["f"]], [{1, 2, 3}, {4, 5, 6}])
        self.assertEqual([set(u) for u in r["d"]], [{7, 8}, {9, 10}])
        squad = {**{i: "F" for i in range(14)}, **{i: "D" for i in range(20, 27)}}
        last = list(range(12)) + list(range(20, 26))
        team, extra = project(last, squad, {0}, {12: 5, 13: 9})
        self.assertEqual(extra, [13])
        self.assertEqual(len(team), 18)


    def test_facts(self):
        card = dict(careerTotals=dict(regularSeason=dict(goals=99, assists=40, points=139, gamesPlayed=300)),
                    seasonTotals=[dict(leagueAbbrev="NHL", gameTypeId=2, gamesPlayed=180, teamName=dict(default="Boston Bruins"))])
        t = " ".join(x for _, x in player_facts("X", card, [], ("Boston", "Bruins"), True))
        self.assertIn("100e but", t)
        self.assertIn("ancien club, Boston Bruins, avec qui il a joué 180", t)
        self.assertEqual(player_facts("X", card, [], ("Dallas", "Stars"), False), [])


    def test_name_matching(self):
        p = {1: "Leevi Meriläinen", 2: "Sebastian Aho", 3: "Mitchell Marner"}
        self.assertEqual(find("Leevi Merilainen", p), 1)
        self.assertEqual(find("Mitch Marner", p), 3)
        self.assertIsNone(find("John Doe", p))


    def test_two_players_same_name(self):
        row = lambda c, g: dict(name="Elias Pettersson", categoryIdentifier=c, groupIdentifier=g, injuryStatus="ir" if c == "oi" else None, gameTimeDecision=False)
        ln, out, _ = from_dfo(dict(teamAbbreviation="VAN", players=[row("oi", "ir"), row("ev", "d1")]),
                              {1: "Elias Pettersson", 2: "Elias Pettersson"}, {1: "F", 2: "D"})
        self.assertEqual((ln["d"], out), ([[2]], {1: "ir"}))


    def test_bilan(self):
        team = lambda n: dict(name=n, abbr=n[:3].upper())
        g = dict(id=9, day="2026-12-30", start="2026-12-31T00:00:00Z", live=False, home=team("Kings"), away=team("Leafs"), odds=dict(home=1.6),
                 combos={"00": dict(home=.7, away=.3, over={"5.5": .6, "6.5": .5})},
                 players=[dict(id=1, name="A", g=.3, a=.9, out=False, streak=[0, 0, 0]), dict(id=2, name="B", g=.5, a=.1, out=False, streak=[0, 0, 0]), dict(id=3, name="C", g=2, a=2, out=True, streak=[9, 9, 9])])
        before, after = datetime(2026, 12, 30, 20, tzinfo=timezone.utc), datetime(2026, 12, 31, 8, tzinfo=timezone.utc)
        b = bilan.update([], [g], [], {}, before)
        b = bilan.update(b, [g], [], {}, before)  # deux passages : pas de doublon
        self.assertEqual([c["key"] for c in b], ["home", "over5.5", 1, 1, 2])
        g["combos"]["00"].update(home=.55, away=.45)
        x = bilan.update(b, [g], [], {}, before)  # pronostic modifié avant le match
        self.assertEqual([(c["old"], c["new"]) for c in bilan.changements(x)[9]], [("Victoire : Kings", "Match trop serré")])
        self.assertEqual(len(bilan.changements(bilan.update(x, [g], [], {}, before))[9]), 1)
        g["combos"]["00"].update(home=.2, away=.8)
        b = bilan.update(b, [g], [], {}, after)  # match commencé : conseil figé
        self.assertEqual(b[0]["key"], "home")
        rows = [dict(playerId=1, goals=0, assists=1)] + [dict(playerId=50 + i, goals=0, assists=0) for i in range(35)]
        end = dict(id=9, homewin=True, hg=2, ag=2, extra=True, hf=3, af=2)
        b = bilan.update(b, [], [end], {9: rows}, after)
        self.assertEqual([c["res"] for c in b], [1, 0, 1, 1, "annulé"])
        r = bilan.resume(b)
        self.assertEqual((r["types"][0]["gain"], r["types"][4]["n"], r["matches"]), (6.0, 0, 1))


    def test_player_removed_from_roster(self):
        row = dict(name="Nikita Kucherov", categoryIdentifier="ev", groupIdentifier="f1", injuryStatus=None, gameTimeDecision=False)
        ln, out, _ = from_dfo(dict(teamAbbreviation="TBL", players=[row]), {1: "Nikita Kucherov", 2: "Brayden Point"}, {2: "F"})
        self.assertEqual((ln["f"], out), ([], {1: "retiré"}))


    def test_player_sheet(self):
        g = dict(id=1, season=1, type=2, date="2026-12-29", home="AAA", away="BBB", hf=3, af=2, homewin=True, hgoalie=9, agoalie=8, goalies=[(9, 2, 30), (8, 3, 25)])
        rows = {1: [dict(playerId=5, teamAbbrev="BBB", positionCode="C", goals=1, assists=2, shots=4, ppPoints=1, timeOnIcePerGame=1201.0)]}
        ro = dict(BBB=dict(forwards=[dict(id=5, sweaterNumber=7, positionCode="C")], defensemen=[], goalies=[dict(id=8, sweaterNumber=30, positionCode="G")]))
        f = fiches.build([g], rows, ro, dict(BBB={5: "X Y", 8: "Z W"}), 1)
        self.assertEqual(f[5]["s"], [1, 1, 2, 4, 1, 1201])
        self.assertEqual(f[5]["log"], [["12-29", "AAA", 0, 2, 3, "P", 1201, 1, 2, 4]])
        self.assertEqual((f[8]["s"], f[8]["log"][0][6:]), ([1, 1, 0, 25, 3], [25, 3]))


    def test_value(self):
        r = lambda g, a: dict(goals=g, assists=a)
        self.assertEqual(bilan.series([r(0, 0), r(1, 0), r(0, 1), r(0, 2)]), [3, 2, 0])
        self.assertEqual(bilan.series([]), [0, 0, 0])
        x = dict(id=1, name="A B", g=.1, a=.4, up=[1.15, 1.2, 2], rise=True, streak=[0, 0, 0])
        v = bilan.value([x], {})
        self.assertEqual((v["k"], v["b"], v["key"]), ("Passeur", "A B, passe décisive", 1))
        self.assertEqual(bilan.value([x], {"Passeur": 1})["k"], "Pointeur")
        self.assertIsNone(bilan.value([dict(x, up=[1.05, 1.09, 2])], {}))  # le but est sous 30 %
        self.assertIsNone(bilan.value([dict(x, up=None)], {}))
        self.assertIsNone(bilan.value([dict(x, rise=False)], {}))
        hot = dict(x, id=2, name="En série", up=[1, 1.06, 1], rise=False, streak=[3, 3, 0])
        self.assertEqual(bilan.value([x, hot], {})["key"], 2)  # la série passe d'abord
        self.assertEqual(bilan.value([x, dict(hot, up=[1, 1.04, 1])], {})["key"], 1)  # série, mais niveau habituel
        self.assertEqual(bilan.juger(v, {}, [dict(playerId=1, goals=2, assists=0)]), 0)
        self.assertEqual(bilan.juger(v, {}, [dict(playerId=1, goals=0, assists=1)]), 1)


    def test_defender_listed_as_forward(self):
        row = dict(name="Victor Hedman", categoryIdentifier="ev", groupIdentifier="f2", injuryStatus=None, gameTimeDecision=False)
        ln, out, _ = from_dfo(dict(teamAbbreviation="TBL", players=[row]), {1: "Victor Hedman", 2: "Brayden Point"}, {1: "D", 2: "F"})
        self.assertEqual((ln["f"], out), ([[1]], {}))


    def test_versus(self):
        row = lambda g, a: dict(goals=g, assists=a)
        say = lambda rows: [t for _, t in facts.versus("X", rows, ("Dallas", "Stars"))]
        self.assertEqual(say([row(1, 1)] * 5), [])  # trop peu de matchs
        self.assertEqual(say([row(0, 0)] * 9 + [row(0, 1)] * 9), ["X a pointé lors de 9 de ses 10 derniers matchs contre Dallas Stars (9 passes)."])
        self.assertEqual(say([row(1, 0)] * 3 + [row(0, 1)] * 3), ["X a marqué lors de 3 de ses 6 derniers matchs contre Dallas Stars (3 buts)."])
        self.assertEqual(say([row(0, 1), row(0, 0)] * 5), [])

    def test_role(self):
        p = Players()
        row = lambda i, toi, pp, sh: dict(playerId=i, positionCode="C", goals=0, assists=1, shots=sh, timeOnIcePerGame=toi, ppTimeOnIce=100, ppTimeOnIcePctPerGame=pp)
        for n in range(40):
            new = n >= 35
            p.feed(row(1, 900, .3, 2)); p.feed(row(2, 1200 if new else 900, .6 if new else .3, 4 if new else 2)); p.feed(row(3, 600 if new else 900, .3, 2))
        p.feed(row(4, 1200, .6, 4))
        self.assertIsNone(p.role(4))  # trop peu de matchs
        self.assertEqual(p.now(4, "F"), p.rates(4, "F"))
        self.assertAlmostEqual(p.now(1, "F")[1] / p.rates(1, "F")[1], 1, delta=.03)
        self.assertGreater(p.now(2, "F")[1], p.now(1, "F")[1])
        self.assertLess(p.now(3, "F")[1], p.now(1, "F")[1])
        L = [row(2, 900, .6, 2)] * 20
        self.assertGreater(bilan.hausse(p, 2, "F", L)[1], 1.1)
        self.assertIsNone(bilan.hausse(p, 2, "F", L, listed=False))
        self.assertIsNone(bilan.hausse(p, 1, "F", L))  # pas assez de power play

    def test_old_club(self):
        card = lambda n: dict(seasonTotals=[dict(leagueAbbrev="NHL", gameTypeId=2, teamName=dict(default="Dallas Stars"), gamesPlayed=n)])
        for fn in (lambda c: facts.player_facts("X", c, [], ("Dallas", "Stars"), False), lambda c: facts.goalie_facts("X", c, ("Dallas", "Stars"), False)):
            self.assertEqual(fn(card(100)), [])
            self.assertIn("101 matchs", fn(card(101))[0][1])

    def test_combis(self):
        def game(i, pts, goal, hour=0):
            n = lambda p: -math.log(1 - p)
            return dict(id=i, day="2026-12-30", start=f"2026-12-31T{hour:02}:00:00Z", live=False, home=dict(name="H", abbr=f"H{i}"), away=dict(name="A", abbr=f"A{i}"), odds={},
                        combos={"00": dict(home=.5, away=.5, over={"5.5": .55, "6.5": .45})},
                        players=[dict(id=i * 10, name=f"J{i}", g=n(goal), a=n(pts) - n(goal), out=False, streak=[0, 0, 0])])
        gs = [game(1, .8, .4), game(2, .75, .45, 1), game(3, .7, .3, 2), game(4, .5, .2, 3)]
        t0, t1 = datetime(2026, 12, 29, 20, tzinfo=timezone.utc), datetime(2026, 12, 30, 20, tzinfo=timezone.utc)
        b = combis.update([], gs, [], {}, t0)
        s, f = b
        self.assertEqual([c["key"] for c in s["legs"]], [10, 20])  # 3 sélections : 42 %, trop peu
        self.assertAlmostEqual(combis.proba(s["legs"]), .6, 3)
        for c in b:
            self.assertEqual(len({x["id"] for x in c["legs"]}), len(c["legs"]))  # un seul match par sélection
        self.assertFalse({(x["id"], x["key"]) for x in s["legs"]} & {(x["id"], x["key"]) for x in f["legs"]})
        b = combis.update(b, gs, [], {}, t1)
        gs[2] = game(3, .9, .3, 2)
        b = combis.update(b, gs, [], {}, t1)  # le jour même : un meilleur choix ne change rien
        self.assertEqual(([c["key"] for c in b[0]["legs"]], b[0]["log"]), ([10, 20], []))
        gs[0]["players"][0]["out"] = True
        x = combis.update(b, gs, [], {}, t1)  # absence : combiné refait et signalé
        self.assertEqual(([c["key"] for c in x[0]["legs"]], len(x[0]["log"])), ([30, 20], 1))
        night = datetime(2026, 12, 31, 0, 30, tzinfo=timezone.utc)
        self.assertEqual([c["key"] for c in combis.update(b, gs, [], {}, night)[0]["legs"]], [10, 20])  # commencé : figé
        end = lambda i: dict(id=i, date="2026-12-30", homewin=True, hg=2, ag=2, extra=True, hf=3, af=2)
        rows = lambda i, a: [dict(playerId=i * 10, goals=0, assists=a)] + [dict(playerId=900 + j, goals=0, assists=0) for j in range(35)]
        late = datetime(2026, 12, 31, 8, tzinfo=timezone.utc)
        y = combis.update(b, [], [end(1)], {1: rows(1, 1)}, late)
        self.assertEqual((y[0]["res"], y[0]["legs"][0]["res"]), (None, 1))
        self.assertEqual(combis.update(y, [], [end(1), end(2)], {1: rows(1, 1), 2: rows(2, 1)}, late)[0]["res"], 1)
        self.assertEqual(combis.update(y, [], [end(1), end(2)], {1: rows(1, 1), 2: rows(2, 0)}, late)[0]["res"], 0)
        z = combis.update(y, [], [end(1), end(2)], {1: rows(1, 1), 2: rows(7, 0)}, late)  # joueur non aligné : sélection retirée
        r = combis.resume(z)
        self.assertEqual((z[0]["res"], r["score"][0]["ok"], r["last"][-1]["p"] if r["last"] else None), (1, 1, .8))

    def test_special_games(self):
        ev = lambda n, v, neutral=True: dict(specialEvent=dict(name=dict(default=n)), venue=dict(default=v), neutralSite=neutral)
        self.assertEqual(facts.special(ev("Discover NHL Winter Classic", "Rice-Eccles Stadium"))["tag"], "Match en plein air")
        self.assertEqual(facts.special(ev("2027 NHL Stadium Series", "AT&T Stadium"))["tag"], "Match en stade")
        self.assertEqual(facts.special(ev("2026 NHL Global Series", "Veikkaus Arena"))["tag"], "Terrain neutre")
        self.assertIsNone(facts.special(ev("Original 6 Series", "Madison Square Garden", False)))
        self.assertIsNone(facts.special(dict(venue=dict(default="T-Mobile Arena"), neutralSite=False)))


unittest.main() if __name__ == "__main__" else None
