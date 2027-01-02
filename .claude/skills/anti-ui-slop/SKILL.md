---
name: anti-ui-slop
description: Règles de design contre l'interface générique « faite par une IA » (dégradés violets, cartes partout, emojis en icônes, textes creux). À lire AVANT de créer, modifier ou relire toute interface du projet - web/template.html, une page, une section, une carte, un tableau, un graphique, du CSS ou un texte affiché. Aussi quand l'utilisateur dit « slop », « trop IA », « générique », « plus beau », « refais le design ».
---

# Anti-UI slop

Une interface est du « slop » quand elle irait aussi bien à n'importe quel autre produit.
Test : si on remplace « NHL » par « comptabilité » et que rien ne choque, c'est à refaire.

## Validation obligatoire

Ne rien modifier sans l'accord de l'utilisateur. D'abord présenter ce qui change, où et pourquoi (avec une capture ou une maquette hors du dépôt si c'est visuel), puis attendre son oui. L'accord vaut pour ce qui a été présenté, pas pour la suite.

## Avant de coder

1. Lire les variables et les classes de `web/template.html`. Réutiliser avant d'ajouter.
2. Écrire en une phrase ce que le visiteur vient chercher sur cet écran. Cette information est la plus grosse et la première. Le reste est secondaire ou disparaît.
3. Modifier `web/template.html`, jamais `public/index.html`, qui est généré.

## L'identité de Slapstat+ (à garder)

- **Affiches de match** : deux aplats aux couleurs des équipes, séparés par une diagonale. C'est la signature du site, réservée aux matchs : ne pas la copier ailleurs comme décor.
- **Couleurs** : uniquement les variables de `:root` (`--bg --ink --mut --line --soft --top --home --away --hs --as`). Rouge = domicile, bleu = extérieur, partout. Les couleurs d'équipe ne servent qu'à désigner une équipe. Toute nouvelle couleur passe par `light-dark()`.
- **Typographie** : Barlow Condensed 700 pour les titres et les gros chiffres, Barlow pour le texte, Archivo pour le logo seul. Pas de police en plus.
- **Tailles** : reprendre celles qui existent ; 14px minimum pour un nouveau texte.
- **Arrondis** : 8px pour les contrôles, 12px pour les blocs, 50% pour les portraits et les points.

Ne changer cette identité que si l'utilisateur le demande.

## Interdits

**Décor**
- Dégradés (surtout violet, indigo ou rose), texte en dégradé, halos, taches floues, effet verre.
- Ombres sur les blocs posés dans la page. Une ombre signale seulement ce qui flotte (menu, fenêtre).
- Bordure colorée à gauche d'une carte, trait décoratif sous un titre.
- Emojis ou icônes posés devant chaque titre. Une icône doit remplacer un mot ou aider à agir.

**Mise en page**
- Tout mettre en cartes. Carte = objet cliquable ou indépendant. Sinon : titre, espace, ligne fine.
- Carte dans une carte.
- Rangée de trois blocs « icône + titre + phrase », grand bandeau d'accueil vide, tout centré.
- Rangée de statistiques géantes qui n'aident aucune décision.
- Pastilles et badges partout. Un signal affiché sur presque tous les éléments ne signale plus rien : le retirer ou le réserver aux cas rares.

**Mouvement**
- Apparition au défilement, cartes qui se soulèvent ou grossissent au survol, chiffres qui défilent, points qui clignotent.
- Une animation montre un changement d'état, dure moins de 200 ms et respecte `prefers-reduced-motion`.

**Textes**
- Slogans et superlatifs : « Boostez vos paris », « révolutionnaire », « puissant », « propulsé par l'IA ».
- Petit surtitre en majuscules au-dessus d'un titre, titre en « Pas X, mais Y », sous-titre qui répète le titre.
- Chiffres, avis ou témoignages inventés. Une donnée absente s'affiche comme absente.

## À faire

- **Hiérarchie** par la taille, la graisse et l'espace avant la couleur. Un seul élément dominant par écran.
- **Espace** : serré dans un groupe, large entre les groupes. Pas le même écart partout.
- **Chiffres** : `tabular-nums` dans les tableaux, format français (`5,5`, `57 %`), toujours avec ce qu'ils mesurent.
- **Données** : tableau pour comparer, phrase pour conclure. Un graphique seulement s'il montre ce que le tableau cache.
- **Textes** : français simple, concret, vouvoiement. Un bouton dit ce qu'il fait (« Tous les matchs », pas « Découvrir »).
- **Paris** : dire l'incertitude aussi clairement que le conseil. Jamais d'urgence ni de promesse de gain.
- **États** : prévoir vide, donnée manquante, nom très long, 1 match et 16 matchs.
- **Accessibilité** : contraste 4,5:1, zones tactiles de 44px, focus visible, vrais `button`, `a` et `table`. Une information ne repose jamais sur la couleur seule.

## Contrôle avant de livrer

Chercher les clichés ; chaque résultat se justifie ou se supprime :

```bash
grep -nEo '(linear|radial|conic)-gradient|backdrop-filter|background-clip: ?text|blur\(|text-transform: ?uppercase|border-left: ?[2-9]px|@keyframes|translateY\(-|scale\(1\.|box-shadow:[^;}]+' web/template.html
```

Puis générer le site (`python3 -m nhl.build`), faire des captures avec Playwright et **les regarder** : 390px et 1280px, en clair et en sombre, page d'accueil et page d'un match. Vérifier :

- L'information principale se repère en deux secondes.
- Rien ne déborde ni ne se chevauche à 390px.
- Chaque élément ajouté manquerait si on l'enlevait. Sinon, l'enlever.
- Le résultat ressemble à Slapstat+, pas à un modèle de site.

## Si on demande une relecture

Lister au plus 7 problèmes, du plus gênant au moins gênant : où, pourquoi ça gêne le visiteur, correction précise. Ne pas inventer de défaut pour remplir la liste, et ne rien modifier sans demande.
