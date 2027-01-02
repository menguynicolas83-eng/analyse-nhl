# Slapstat+ : analyse des matchs NHL

`python3 -m nhl.build` télécharge les données et écrit `public/index.html` (Python 3.11+, aucune dépendance).
`python3 -m unittest tests.test_model` lance les tests.

- `nhl/fetch.py` : NHL, MoneyPuck (xG, usage non commercial, source à citer), DailyFaceoff (lignes, blessés, gardiens)
- `nhl/model.py` : modèle de buts, gardiens, joueurs ; `nhl/lineups.py` : compositions et styles
- `nhl/fiches.py` : fiches des joueurs (saison, 10 derniers matchs) ; photos chargées depuis la NHL
- Conseil « Value fun » : joueur de power play en série, ou dont le rôle grandit, 30 à 50 % de chances ; règle dans `nhl/bilan.py` (`value`), à garder identique dans `tips()` du site
- `nhl/facts.py` : faits marquants ; `nhl/backtest.py` : test sur le passé ; `web/template.html` : interface
- `nhl/bilan.py` : bilan des conseils, conservé dans `bilan.json` (à ne jamais perdre)
- `nhl/combis.py` : combinés du jour (safe et fun), conservés dans `combis.json` (à ne jamais perdre)
- Chaque été, ajouter la nouvelle saison à `SEASONS` dans `nhl/build.py`
