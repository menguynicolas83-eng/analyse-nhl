---
name: web-design-guidelines
description: Relecture technique de l'interface de Slapstat+ (accessibilité, clavier, mobile, contenu long ou vide, images, navigation, mode sombre, vitesse), sans rien modifier. À utiliser quand l'utilisateur demande de relire, vérifier ou auditer l'interface, l'accessibilité, l'ergonomie ou les bonnes pratiques web. Pour le style et l'identité visuelle, utiliser anti-ui-slop.
---

# Relecture technique de l'interface

Ce skill relit et rend une liste de défauts. Il ne modifie rien : toute correction se propose d'abord, puis attend l'accord de l'utilisateur.

## Méthode

1. Relire les fichiers demandés ; sans précision, `web/template.html`. Ne pas relire `public/index.html`, qui est généré depuis ce modèle : les corrections s'y perdraient.
2. Le site est en HTML, CSS et JavaScript sans framework. Une grande partie du contenu est écrite par le script : vérifier aussi le HTML produit dans le JavaScript.
3. Passer les règles ci-dessous. Ouvrir la page avec Playwright pour tout ce que le code seul ne prouve pas (focus, débordement, contraste), à 390px et 1280px, en clair et en sombre.
4. Ne signaler que des défauts constatés. Une règle sans objet sur ce site ne se signale pas.

## Règles

### Accessibilité
- Bouton sans texte : `aria-label`. Icône décorative : `aria-hidden="true"`.
- Champ et liste déroulante : `label` ou `aria-label`.
- `button` pour agir, `a` pour naviguer. Jamais de `div` ou `span` cliquable.
- Image : `alt`, vide si elle est décorative.
- HTML natif (`button`, `table`, `details`, `dialog`) avant ARIA.
- Titres dans l'ordre, sans niveau sauté. Lien d'évitement vers le contenu principal.
- Contenu mis à jour sans action directe : `aria-live="polite"`.
- Contraste du texte : 4,5:1, ou 3:1 à partir de 24px (ou 18,7px en gras).
- Une information ne repose jamais sur la couleur seule.

### Clavier et focus
- Tout ce qui se clique s'atteint et s'active au clavier.
- Focus visible avec `:focus-visible`. Jamais `outline: none` sans remplacement.
- Un élément fixe ou flottant ne cache pas l'élément qui a le focus.
- Menu et fenêtre : Échap les ferme et le focus revient au bouton d'origine.

### Formulaires
- Bon `type` et bon `inputmode` (cote : `decimal`). Virgule et point acceptés pour les décimales.
- Ne jamais bloquer le collage.
- Case à cocher : son libellé est cliquable aussi.
- Erreur affichée à côté du champ, avec la façon de la corriger.

### Mobile et toucher
- Zones tactiles de 44px. `touch-action: manipulation` sur les contrôles.
- `overscroll-behavior: contain` dans les fenêtres et panneaux qui défilent.
- Blocs pleine largeur : tenir compte de `env(safe-area-inset-*)`.
- Aucun défilement horizontal de la page. Un tableau large défile dans son conteneur.
- Zoom jamais bloqué (`user-scalable=no`, `maximum-scale=1`).

### Contenu
- Textes courts, moyens et très longs : ni débordement ni chevauchement. `min-width: 0` dans les flex et les grilles.
- Liste ou donnée vide : un message clair, jamais un bloc cassé, `undefined` ou `NaN`.
- Chiffres en colonnes : `tabular-nums`.
- Dates et nombres : format français, avec `Intl` ou `toLocaleString('fr-FR')`. Le fuseau horaire est celui annoncé au visiteur.
- Espace insécable entre un nombre et son unité, et avant `:` `;` `?` `!` `%`.
- `…` et non `...`. Guillemets « ».
- Titres : `text-wrap: balance`.
- Noms de marque et sigles d'équipe : `translate="no"`.
- Un bouton nomme son action. Une erreur dit quoi faire ensuite.

### Images
- `width` et `height` explicites, ou place réservée en CSS, pour que la page ne saute pas.
- `loading="lazy"` sous la première partie visible.
- Photo absente ou en échec : un repli lisible.

### Navigation et état
- L'adresse garde l'état utile : jour, match, page, onglet. Un lien partagé rouvre le même écran.
- Le bouton Retour du navigateur ramène à l'écran précédent.
- Un lien s'ouvre dans un nouvel onglet avec Ctrl ou Cmd + clic.

### Animations
- Respecter `prefers-reduced-motion`.
- Animer seulement `transform` et `opacity`. Jamais `transition: all`.

### Mode sombre
- `color-scheme` défini. `<meta name="theme-color">` accordé au fond, en clair et en sombre.
- `select` : `background-color` et `color` explicites.
- Survol, appui et focus plus contrastés que l'état de repos.

### Vitesse
- `preconnect` vers les domaines de polices et d'images. Polices en `display=swap`.
- Plus de 50 éléments à l'écran : `content-visibility: auto` ou affichage à la demande.
- Ne pas alterner lectures et écritures de mise en page dans une boucle.

## Rendu

En français, du plus gênant au moins gênant pour le visiteur :

```text
web/template.html:42 - bouton du menu sans aria-label → ajouter aria-label="Menu"
web/template.html:87 - photo sans dimensions, la page saute → réserver la place en CSS
```

- Une ligne par défaut : endroit, problème, correction proposée.
- Séparer ce qui a été vu à l'écran de ce qui est seulement lu dans le code.
- Dire ce qui n'a pas pu être vérifié. S'il n'y a aucun défaut, le dire simplement.
- Finir en demandant quelles corrections appliquer. Ne rien modifier avant la réponse.

## Source

Adapté et traduit de [Web Interface Guidelines](https://github.com/vercel-labs/web-interface-guidelines) (`command.md`), © 2025 Vercel Labs, licence MIT, voir `LICENSE`.
Retiré : règles propres à React et règles d'écriture anglaises. Ajouté : règles propres à Slapstat+.
Les règles sont figées ici : ne pas les télécharger pendant une relecture.
