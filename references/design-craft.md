# Métier : typographie, mouvement, plateformes

À lire avant d'écrire ou de retoucher un écran (étapes 4 et 6c), et par les sous-agents `motion` et `a11y`.
Les valeurs viennent de l'ADN (`design-directions.md`) et des analyses citées en fin de fichier. Un chiffre marqué
« à vérifier sur la source officielle » n'a été recoupé par aucune analyse : le confirmer avant de l'imposer.

## 1. Typographie

| Sujet | Règle |
|---|---|
| Familles | 1 sans pour l'UI + 1 mono (données, identifiants) ; 1 display au plus, comme variable de famille. Chaque famille a un repli système nommé. |
| Échelle | 8 à 10 tailles tokenisées (`--fs-*`), aucune valeur hors échelle ni demi-pixel. Chaque pas de titre ≥ 1,25× le suivant (sinon hiérarchie plate, seuil de `impeccable.md` §3.4) ; ≥ 1,3× dès 1024 px de large, 1,2× en dessous : un palier de largeur d'écran (`design-taste-frontend.md` §3.2). |
| Contraste d'échelle | Selon le genre : console 1,8–2×, app 3×, vitrine jusqu'à 7× (titre / corps). |
| Corps | Site 16–17 px, interligne 1,5–1,65. App 13–14 px, interligne ≥ 1,3. Plancher **12 px** (11 px en capitales espacées ≥ +0,06em). |
| Titres | Interligne inverse de la taille : 0,94–1,08 pour une display, ≈ 1,05 pour un grand titre. Plus d'espace au-dessus d'un titre qu'en dessous. `text-wrap: balance`. |
| Paragraphes | `text-wrap: pretty`. Mesure **≤ 65ch** (cible 40–46ch en vitrine, ADN-17). Jamais de texte justifié. |
| Tracking | Proportionnel à la taille : 0 sur le corps ; −0,01em vers 24 px ; −0,03 à −0,045em au-delà de 40 px ; plancher −0,045em. Capitales : +0,04 à +0,08em (mono +0,14em). Corps jamais au-delà de +0,05em. |
| Graisses | 2 graisses pour ≥ 85 % des textes (400 / 500, 600 pour les titres) ; ≥ 700 réservé à une display assumée. La taille et le serrage portent un titre, pas le gras. |
| Chiffres | `font-variant-numeric: tabular-nums` global sur `body` en app ; obligatoire sur montants, tableaux, compteurs, minuteurs. Un nombre ne se sépare pas de son unité (espace insécable : `10 Mo`). |
| Clair sur sombre | Un peu plus d'interligne et de tracking, un cran de graisse en plus si le texte paraît maigre. |
| Capitales | Libellés de groupe, en-têtes de colonne, sur-titres uniquement ; jamais un bouton ni une phrase. |
| Ponctuation (fr) | `…` et non `...` ; guillemets « » avec espaces insécables ; casse de phrase partout. |
| Polices | Locales (`@font-face` + `font-display: swap`), jamais chargées depuis un CDN à l'exécution ; seules les graisses utilisées sont embarquées. |

## 2. Mouvement

### 2.1 Faut-il animer ?

| Fréquence d'exposition | Décision |
|---|---|
| > 100 fois par jour (raccourci, palette de commandes, saisie) | aucune animation |
| Déclenché au **clavier** | aucune animation (ou instantané) |
| Dizaines de fois par jour (survol de liste, onglets) | réduire à un changement de couleur ≤ `--dur-1` |
| Occasionnel (menu, modale, tiroir, toast) | animation standard |
| Rare (premier lancement, succès important) | un moment soigné, un seul par parcours |

Une animation a un but parmi cinq : garder la cohérence spatiale, montrer un état, expliquer, répondre à un geste,
éviter un saut brutal. « C'est joli » ne suffit pas pour une interaction fréquente.

### 2.2 Tokens et règles

| Sujet | Règle |
|---|---|
| Courbe | **Une** courbe de sortie forte par famille (`--ease-out`, valeur du preset). Pas d'`ease-in` sur une interface ; `ease-in-out` seulement pour un déplacement à l'écran ; `linear` pour une progression continue. |
| Durées | `--dur-1..4` = **120 / 180 / 260 / 420 ms** : état, petit popover, menu / tiroir, grande transition. UI fréquente < 300 ms ; modale et tiroir ≤ 500 ms. |
| Sortie | Sortie = entrée − 20 % (260 → 210 ms). Entrée et sortie par le même chemin. |
| Appui | `:active { transform: scale(.97) }` (plage .95–.98) en `--dur-1`, ou rien (famille B). Retour dès l'appui, pas au relâchement. |
| Apparition | Jamais depuis `scale(0)` : partir de `scale(.95)` + `opacity: 0`. Déplacements de 2 à 8 px (révélation ≤ 18 px). |
| Origine | `transform-origin` au **déclencheur** pour menus, popovers, infobulles ; les modales restent centrées. |
| Survol | Seulement sous `@media (hover: hover) and (pointer: fine)` ; au toucher, reporter sur l'état pressé. Bouger un enfant de la carte, pas la carte ni ses voisines. |
| Propriétés | N'animer que `transform` et `opacity` (jamais `width`, `height`, `top`, `left`, `margin`, `padding`). Jamais `transition: all`. `will-change` seulement après avoir vu un défaut. |
| Cascade | 30–80 ms entre éléments, une seule entrée par conteneur, jamais sur une UI fréquente, jamais bloquante. |
| Interruption | Une transition doit pouvoir repartir de la valeur **affichée** ; pour ce qui se déclenche en rafale, transitions CSS plutôt que `@keyframes`. |
| Gestes | Ressort sans dépassement par défaut (amortissement 1, réponse 0,3–0,4 s) ; léger élan (≈ 0,8) et `bounce: 0.2` seulement après un lancer (flick), jamais par défaut (`apple-design.md` §3.1). Valeurs à vérifier sur la documentation officielle d'Apple. |
| Durée longue | Tout ce qui bouge plus de 5 s à côté d'un contenu a un bouton pause. Pas de boucle lente vers 0,2 Hz. |
| Chargement | Indicateur après 150–300 ms, visible au moins 300–500 ms (`web-design-guidelines.md` §3) ; squelette à la forme du contenu final. |
| Mouvement réduit | `@media (prefers-reduced-motion: reduce)` agit sur les **tokens** de durée : les déplacements disparaissent, opacité et couleur restent (fondu court ≈ 200 ms ou durées à 1 ms selon le preset). Le contenu n'est jamais caché au repos. |

La personnalité de mouvement se choisit à l'étape 0 : « net et rapide » (outil pro, familles B et C) ou « doux »
(grand public, familles A et D). Le mouvement ne se valide pas statiquement : le signaler comme test manuel à
la clôture.

## 3. Plateformes

### 3.1 Web : site et landing

- Premier écran = une thèse, pas un en-tête. Test : que retient le visiteur une heure après ?
- Corps 16–17 px, mesure ≤ 65ch, sections rythmées par l'échelle (`section-y` en clamp).
- Breakpoints tokenisés `--bp-*` (au moins un mobile, 760–768 px) ; vérifier 390 / 768 / 1280 / 1440.
- Champs ≥ 16 px sur mobile ; ne jamais bloquer le zoom (`user-scalable=no`, `maximum-scale=1` interdits).
- Cibles : 24×24 px minimum (WCAG 2.5.8), 44 px visé sur mobile.
- `color-scheme` sur `<html>` si thème sombre ; `<meta name="theme-color">` égal au fond.
- Images : `width` et `height` posés, `alt` réel, `loading="lazy"` hors premier écran.

#### Contrôles natifs : listes déroulantes et curseurs

Symptôme : le champ `<select>` est stylé mais la liste ouverte garde le surlignage bleu, la police et les angles du
système ; le curseur `type="range"` reste gris. Quatre causes :

1. **La liste ouverte d'un `<select>` classique ignore presque tout le CSS.** Sur `option`, seules quelques
   propriétés passent, selon le navigateur et le système (MDN, `<option>` : Chromium peut accepter `color`,
   `background-color`, `font-family`) ; Safari macOS garde le menu du système. Le surlignage reste celui du système.
   Seule la **liste personnalisable** (`appearance: base-select` sur `select` et `::picker(select)`, navigateurs Chromium
   135+ : Chrome, Edge) se stylise entièrement : `::picker(select)`, `option:checked`, `option:hover`, `::checkmark`,
   `::picker-icon`, `:open`. Ailleurs, la liste classique revient d'elle-même.
2. **Curseur WebKit sans `appearance: none`** : pour que le bouton (`::-webkit-slider-thumb`) et le rail
   (`::-webkit-slider-runnable-track`) prennent un style dans Chrome, Edge et Safari, la pratique courante pose
   `-webkit-appearance: none` sur le curseur et sur le bouton (non confirmé par MDN : à vérifier au test à la main).
3. **Une liste de sélecteurs qui mêle deux moteurs est jetée en entière** :
   `input::-webkit-slider-thumb, input::-moz-range-thumb { … }` n'est appliqué par aucun navigateur, car chacun
   ignore toute la règle dès qu'un sélecteur lui est inconnu (MDN, « Selector list »). Même piège avec
   `::-moz-range-track`, et avec `::picker(select)` à côté d'autres sélecteurs hors d'un
   `@supports (appearance: base-select)`.
4. **Thème sombre sans `color-scheme: dark`** : liste ouverte, barres de défilement et champs natifs restent clairs.

Correctif (c'est ce que génère `tokens/base.css`) :

- `:root { color-scheme: dark; }` (ou `light`) selon la surface de page ;
- `accent-color` (couleur d'action) sur case à cocher, bouton radio, curseur et `progress` ;
- `select` : `appearance: none`, fond, texte et bordure des jetons, flèche dessinée en `currentColor` (pas d'image
  à couleur figée), place réservée à droite ; `option` : fond et texte des jetons ;
- un bloc `@supports (appearance: base-select)` à part : liste ouverte (fond, bordure, rayon, ombre), option
  survolée et option choisie aux couleurs des jetons ;
- curseur : une règle par pseudo-élément (`::-webkit-slider-runnable-track`, `::-webkit-slider-thumb`,
  `::-moz-range-track`, `::-moz-range-progress`, `::-moz-range-thumb`), bouton de 24 px (WCAG 2.5.8), focus visible
  par `:focus-visible`.

Contrôlé par `kosmos design audit` : `FORM-VENDOR-MIX` (❌), `FORM-RANGE-APPEARANCE`, `FORM-SELECT-NATIVE`,
`FORM-RANGE-NATIVE`, `FORM-COLOR-SCHEME` (⚠️). Fond de page non mesurable : « non vérifié », pas de constat.
Limites de ces règles : `color-scheme: light dark` ne compte pas comme sombre (la liste reste claire sur un système
clair) ; un `appearance` posé par `:has(select)` ou par une classe absente du balisage n'est pas reconnu ; le CSS
écrit en JavaScript (styled-components, `colorScheme`) et les classes Tailwind de `body` ne sont pas lus ; un seul
pseudo-élément `::-webkit-…` mêlé à des sélecteurs ordinaires n'est pas signalé.

Test à la main : ouvrir la liste et déplacer le curseur dans Chrome (ou Edge), Firefox et Safari ; au clavier,
Tab jusqu'au champ, flèches et Entrée dans la liste, flèches sur le curseur, anneau de focus visible à chaque étape.
Sous Windows, vérifier la liste ouverte en thème sombre : c'est là que les couleurs du système se voient.

### 3.2 Dashboard

- « L'app dans une carte » (ADN-16) ; contenu borné 1 100–1 320 px ; densité 7 par défaut.
- Corps 13–14 px, `tabular-nums` global, lignes de tableau 44–48 px, en-têtes de colonne en capitales 11 px.
- Chaque vue dessine ses états : vide, chargement (squelette), erreur, dense (1 000+ lignes : virtualiser au-delà
  de 50 éléments), texte très long.
- Données : ≤ 2 séries distinguées par la couleur ; au-delà, étiquettes directes ou motifs ; série / fond ≥ 3:1.
- Une action primaire par vue ; le reste en menu. Navigation de 1er niveau ≤ 5 entrées (au-delà, regrouper).
- Pas de verre ni de flou décoratif (⚠️) : la lisibilité des données passe avant.

### 3.3 Mobile (iOS, Android, React Native / Expo)

| Sujet | Règle |
|---|---|
| Cibles tactiles | **44 × 44 pt** (iOS), **48 × 48 dp** (Android ; 8 dp entre deux cibles, à vérifier sur la source officielle). Une petite icône garde son dessin mais reçoit une zone tactile pleine. |
| Texte | Corps 16 sp / 17 pt, plus petit texte 11 pt / sp — à vérifier sur la source officielle. Respecter la taille choisie par l'utilisateur (Dynamic Type, échelle de police Android). |
| Barres | Barre du haut 44 pt / 64 dp, barre d'onglets 49 pt / navigation 80 dp — à vérifier sur la source officielle. |
| Safe areas | Chaque bord de chaque écran est protégé **une seule fois** : en-tête natif = haut protégé, l'écran gère son bas sauf si une barre d'onglets le couvre ; écran sans en-tête = haut et bas. RN : `react-native-safe-area-context` + `SafeAreaProvider` à la racine (le `SafeAreaView` du cœur n'agit que sur iOS). Android est bord à bord par défaut depuis Expo SDK 54. Web mobile : `viewport-fit=cover` + `env(safe-area-inset-*)`. |
| Gestes | Ne pas capter le balayage du bord (retour). Tout geste a une alternative visible (WCAG 2.5.1). |
| Navigation | Déduite des maquettes **avant** de coder un écran, par 4 signaux (ci-dessous). La « chrome » (barre d'onglets, en-tête, tiroir) est construite une fois, pas dans chaque écran. |
| Tokens | Un seul module de tokens ; Swift et Kotlin générés : `kosmos design build <tokens.json> --out <dossier> --targets swift,kotlin`. |
| Preuve | Capture pleine hauteur de chaque écran ; noter quelles plateformes ont vraiment tourné (un aperçu web ne prouve ni les safe areas ni le clavier). |

Les 4 signaux de navigation :

| Signal dans les maquettes | Structure |
|---|---|
| Même barre du bas sur plusieurs écrans | onglets frères sous un même layout |
| Flèche retour dans l'en-tête | écran enfant d'une pile |
| Feuille, overlay, dialogue | route modale (si elle compte dans l'historique) ou composant local |
| Menu hamburger | tiroir |

Faux amis : des onglets dans le contenu (contrôle segmenté) et un bouton flottant sont des composants, pas des
routes. Une barre d'onglets atypique (flottante, pilule) = composant personnalisé.

Pièges HTML → React Native (tous silencieux) :

| Piège | Correction |
|---|---|
| `flex` = ligne sur le web, colonne en RN | donner une direction explicite à chaque conteneur flex |
| Texte hors `<Text>` | toute chaîne dans `<Text>` ; vérifier toutes les branches |
| `rem` : 16 px sur le web, 14 en Nativewind | aligner la base (16) sinon tout rétrécit |
| `--radius` calculé par `calc()` | résoudre en nombres |
| `oklch()` non lu | convertir en hex une fois, dans le module de tokens |
| Ombres | `boxShadow` sur la nouvelle architecture ; sinon `shadow*` iOS + `elevation` Android avec fond |
| `hover:` jamais déclenché | reporter sur l'état pressé (`Pressable`) |
| Dégradés CSS | bibliothèque de dégradé natif |
| Champ de saisie | évitement du clavier, testé clavier ouvert (erreurs et boutons atteignables) |
| Hex en dur dans un écran | interdit : tout passe par le module de tokens |

### 3.4 Desktop (natif, Electron, Tauri)

- Densité 6 par défaut ; contrôles 28 / 32 / 36 px (famille B), lignes 44–48 ; fenêtre testée à sa largeur minimale.
- Clavier d'abord : chaque action fréquente a un raccourci, affiché dans les menus et les infobulles ; focus
  visible partout ; aucune animation sur une action clavier.
- Matériaux translucides (barres, panneaux latéraux) : natifs sur macOS, possibles sur Windows 11 (Mica,
  Acrylic). Toujours un repli `prefers-reduced-transparency: reduce` (fond opaque, pas de flou) et
  `prefers-contrast: more` (fond quasi plein, bordure contrastée). Jamais deux surfaces translucides claires
  empilées ; texte sur matériau : contraste plus fort et un cran de graisse en plus, jamais de gris plat.
- Tâche modale = surface + voile + arrière-plan repoussé ; panneau non bloquant = translucide sans voile.
- Le défilement élastique est celui de l'OS : ne pas le refaire.

## Sources

Les chemins `docs/…` ci-dessous désignent le dossier de recherche du projet (`design-to-dev-evolution/docs/`), hors du paquet publié.

- `docs/02-references/ADN-commun.md` §2 (ADN-06 à 11, 16 à 21) et §3 (familles).
- `docs/04-synthese.md` §4 (arbitrages 1, 6, 11).
- Analyses `docs/03-skills/emil-design-eng.md` (fréquence, courbes, durées, appui, origine, survol),
  `apple-design.md` (ressorts, matériaux, 3 préférences d'accessibilité, typo par taille),
  `design-mobile-apps.md` (navigation par 4 signaux, safe areas, pièges React Native, valeurs de plateforme non
  revérifiées), `web-design-guidelines.md` (champs 16 px, zoom, cibles 24 px, chargement, `color-scheme`),
  `impeccable.md` (plancher typo, pas de titre ≥ 1,25×, premier écran), `design-taste-frontend.md` (pas 1,3× dès 1024 px, 1,2× en dessous, mesure).
- Contrôles natifs (vérifié le 8 décembre 2026) : MDN « Customizable select elements », « `<option>` »,
  « Selector list », « color-scheme », « accent-color » ; blog Chrome « A customizable select » (Chrome 135).
- Dépôts amont : github.com/emilkowalski/skills, github.com/designed-by-ai/skills,
  github.com/vercel-labs/web-interface-guidelines, github.com/pbakaus/impeccable, github.com/leonxlnx/taste-skill.
  Idées reformulées, aucun fichier copié.
