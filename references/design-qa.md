# QA design : grille /100, anti-slop, accessibilité, captures, revue neuve

À lire à la sous-étape **6c** (tous les parcours) et à l'étape 9 de Créer. Seuil de livraison : **≥ 85/100 avec
une accessibilité ≥ 24/30**, et aucun ❌ design ouvert. Un ❌ design bloque la **livraison design**, jamais le
backend (seule la sécurité bloque le backend).

## 1. Grille /100

`kosmos design qa <cible>` calcule la part mesurable (rapport `docs/design/qa.md`, gabarit
`templates/design/qa.md`) ; le sous-agent `critique` note le reste, avec une justification d'une ligne par point.
Rien n'est noté sans mesure : un sous-critère dont l'échantillon est vide (aucune couleur, aucun champ, pas de
jetons…) est marqué « non vérifié », ne rapporte aucun point et sort du total mesuré ; un critère sans aucune mesure
passe « à noter ». Le statut est « non noté » seulement quand le seuil de livraison ne peut plus être tranché : max mesuré + max à noter < 85, c'est-à-dire plus de 15 points « non vérifié » (même une note parfaite sur tout le vérifiable n'atteindrait pas 85). `design qa` écrit alors « non noté » (sinon « à compléter par la revue », avec les points non vérifiés listés) ; la décision de livrer revient à l'utilisateur, avec la liste des points non vérifiés. De même, l'audit ne met ✅ que sur une règle dont au moins un fichier visé a été lu.

### 1.1 Esthétique et système (/70)

| # | Critère | Pts | Barème |
|---|---|---|---|
| E1 | Palette et dosage | 12 | rampe neutre cohérente (3) · 1 accent ≤ 5 % (3) · signaux à rôle unique (3) · surfaces par paliers réguliers (3) |
| E2 | Hiérarchie typographique | 12 | ≤ 2 familles + mono (2 ; « <à choisir> » ne compte pas) · ≤ 3 graisses UI (2 ; graisses display déclarées à part, seuil partagé avec G08) · ≤ 10 tailles, 0 hors échelle (3) · contraste d'échelle adapté au genre (2) · tracking proportionnel, capitales rares, chiffres tabulaires (3) |
| E3 | Espacement et densité | 10 | échelle respectée (4) · densité cohérente avec le public (3) · largeurs et mesures bornées (3) |
| E4 | Forme et profondeur | 8 | ≤ 7 rayons, emboîtés (4) · filets 1 px, ombres réservées au flottant (4) |
| E5 | Adhérence au système | 10 | 0 hex hors tokens (4 ; −1 par tranche de 10 % de couleurs hors tokens) · px en dur ≤ 5 % (2) · doc = code (2) · paquet complet, `index.js`, manifeste juste (2) |
| E6 | Composants et états | 8 | survol / actif / désactivé (3) · chargement et vide (3) · variantes documentées en table (2) |
| E7 | Mouvement | 5 | 1 courbe, ≤ 4 durées (3) · amplitudes ≤ 8 px, sobres (2) |
| E8 | Signature | 5 | 1 à 2 marqueurs reconnaissables et réutilisés, sans décor gratuit |

### 1.2 Accessibilité (/30)

| # | Critère | Pts | Barème |
|---|---|---|---|
| A1 | Contraste du texte | 10 | 10 si tous les rôles texte ≥ 4,5:1 sur toutes leurs surfaces ; −2 par rôle en échec utilisé > 50 fois, −1 sinon |
| A2 | Non-texte et focus | 8 | bordures de champ ≥ 3:1 (3) · `:focus-visible` ≥ 3:1 partout (5) |
| A3 | Mouvement réduit | 4 | 4 au niveau des tokens · 2 partiel · 0 absent |
| A4 | Clavier et sémantique | 4 | éléments natifs ou rôles + clavier (2) · ARIA des composites (2) |
| A5 | Responsive et tactile | 4 | breakpoint mobile (2) · cibles ≥ 40–44 px, champs 16 px sur mobile (2) |

### 1.3 Seuils

| Note | Lecture | Suite |
|---|---|---|
| **≥ 85 et A ≥ 24/30** | livrable | verdict `ship` possible |
| 75–84 | bon, à polir | `fix` |
| 60–74 | beau mais fragile | `fix` ou passe Réparer |
| < 60 | à réparer | parcours Réparer |

Repère : les 5 références notent 59 à 75 avec l'accessibilité, 74 à 87 sans. Corriger gris secondaires, bordures
de champ, focus et mouvement réduit rapporte 11 à 18 points sans changer l'apparence. Objectif Kosmos : ≥ 85 avec
une esthétique ≥ 57/70.

## 2. Anti-slop (tics des interfaces générées)

Tout est en ⚠️ par défaut : un tic se justifie par la marque ou le brief, sinon il se corrige. En Créer, le
sous-agent `art-director` l'évite en amont ; l'audit le mesure ; le sous-agent `gout` juge le reste.

### 2.1 Mesuré par `kosmos design audit`

| Règle | Ce qui est détecté | Correction |
|---|---|---|
| `SLOP-FONT` | police réflexe en famille principale : Inter, Roboto, Open Sans, Lato, Montserrat, Poppins, Space Grotesk, Plus Jakarta Sans, Outfit, Instrument Sans / Serif, Fraunces, IBM Plex Sans ; pas signalée si `DESIGN.md` ou `docs/design/brand.md` la nomme (choix documenté) | une famille qui porte la marque ; sortie motivée (charte, accessibilité) |
| `SLOP-VIOLET-GRADIENT` | dégradé violet / indigo (teinte 270–330°, chroma > 0,08) | aplat de la couleur d'action ; ignoré si la marque l'impose |
| `SLOP-GLOW` | halo coloré diffus (flou ≥ 24 px, couleur saturée) | ombre sobre ou filet |
| `SLOP-EMOJI-ICON` | emoji en guise d'icône dans un bouton, un titre h1–h3, un lien ou un élément de liste (un constat par emoji) | jeu d'icônes local |
| `SLOP-GRADIENT-TEXT` | bloc CSS avec `background-clip: text` et un `linear`, `radial` ou `conic-gradient(` | aplat |
| `SLOP-EYEBROWS` | plus de 3 éléments d'un même fichier dont la classe nomme un sur-titre (`eyebrow`, `kicker`, `overline`, `tagline`, `badge-top`) | en garder 1 pour 3 sections au plus |
| `SLOP-BOUNCE` | courbe à rebond (y > 1) | décélération nette (`--ease-out`) |
| `MOTION-ALL` | `transition: all` | lister les propriétés |
| `MOTION-SCALE0` | apparition depuis `scale(0)` | partir de `scale(.95)` + opacité |
| `MOTION-LONG` | durée > 500 ms hors modale, tiroir, toast | tokens `--dur-1..4` |
| `MOTION-LAYOUT` | transition de `width`, `height`, `top`, `left`, `margin`, `padding` | `transform` et `opacity` |

### 2.2 Jugé par le sous-agent `gout`

| Tic | Seuil ou signe | Correction |
|---|---|---|
| Rangée de 3 cartes identiques à icône | icône en tuile + titre + texte, répétée comme structure de page | varier les formes selon le contenu, ou une liste |
| Sur-titres en excès (sans classe parlante) | **> 1 sur-titre pour 3 sections** | en garder 1 sur 3 au plus, ou aucun |
| Crème « premium » beige-laiton | fond crème ou papier très chaud + accent laiton, ocre, bordeaux + texte brun foncé, sans raison de marque | autre tempérament : froid argent, vert profond, monochrome + une touche |
| Textes creux | formules vides (liste ci-dessous) | dire ce que fait le produit, avec un fait vérifiable |
| Cartes imbriquées | une carte dans une carte | une seule boîte, filets à l'intérieur |
| Hiérarchie plate | pas de titre / corps < 1,25× | reprendre l'échelle |
| Texte en dégradé (hors CSS lu par l'audit) | titre rempli d'un dégradé | aplat |
| Faux écran produit | maquette d'app dessinée en `div` dans le héros | vraie capture ou visuel honnête |
| Bande de chiffres | 3–4 statistiques sous le héros, non sourcées | supprimer ou sourcer |
| Numéros de section décoratifs | `01 / 02 / 03` sans ordre réel | retirer |
| Barre latérale colorée | bordure épaisse d'un seul côté d'une boîte arrondie | filet 1 px ou rien |
| Ombres partout | ombre sur le contenu posé | filets ; ombres pour le flottant seulement |
| Fond quadrillé ou halo radial décoratif | motif de fond sans fonction | fond uni par paliers |

Les 4 regroupements où atterrissent les interfaces générées, quel que soit le sujet : (1) crème chaud + serif
display contrastée + accent terracotta ; (2) quasi-noir + accent néon + bords lumineux ; (3) journal « broadsheet »
avec filets fins, serif italique et petites étiquettes mono espacées ; (4) aplats saturés, boîtes noires, ombres
dures décalées, display condensée lourde. Test : si l'esthétique se devine à partir de la seule catégorie du
produit, on retravaille. Une famille A–D reste admise : elle est ancrée sur des références réelles, et le sous-agent
vérifie qu'elle ne glisse pas vers un de ces regroupements.

Formules creuses (français) : « Découvrez … », « Libérez le potentiel », « Passez au niveau supérieur »,
« Une expérience unique », « Révolutionnez votre … », « La solution tout-en-un », « de nouvelle génération »,
« de pointe », « sans effort », « en toute simplicité », triplets « Simple. Rapide. Efficace. », phrases en
« Pas X. Y. » répétées, abus de tirets cadratins, prénoms et sociétés fictifs par défaut, chiffres trop précis
non sourcés (« 99,9 % »).

## 3. Accessibilité : calculé contre jugé

| Calculé par `kosmos design audit` / `qa` | Jugé par le sous-agent `a11y` |
|---|---|
| contraste de chaque rôle texte sur chaque surface, pondéré par les usages (G-01) | ordre de focus logique, focus jamais masqué par un en-tête collant |
| bordures de champ et focus ≥ 3:1 (G-02, G-03) | ARIA des composants composites (menus, onglets, listes, combobox) |
| texte du bouton principal `accent.fg` sur `accent.fill` ≥ 4,5:1 (matrice) | cibles 44 pt / 48 dp sur mobile, 24 px minimum sur le web |
| `:focus-visible` présent et valide (G-03 : `outline: var(--x)` sur une ombre est invalide) ; `outline: none` sans remplacement (`A11Y-OUTLINE`) | safe areas réellement traitées |
| bloc `prefers-reduced-motion` (G-07) | lecteurs d'écran : noms accessibles, annonces (`aria-live`) |
| plancher 12 px (G-09) | erreurs de formulaire près du champ, focus sur la première |
| zoom bloqué (`A11Y-ZOOM`, ❌) ; collage bloqué (`A11Y-PASTE`, ❌) | sens porté par autre chose que la couleur |
| `img` sans `alt` ; `div` / `span` cliquable ; `autocomplete` manquant ; `lang` absent ; champ sans nom | parcours au clavier seul, zoom 200 % |

Contraste : WCAG 2.2 AA — texte 4,5:1 ; grand texte (≥ 24 px, ou ≥ 18,66 px en ≥ 700) 3:1 ; bordure de champ et
focus 3:1. Une couleur avec alpha se mesure **après composition** sur la surface réelle. APCA n'est pas calculé ;
les contrastes sur photo non plus : à juger.

## 4. Captures (outils de navigateur de l'agent)

Pas de dépendance (pas de Playwright installé) : l'agent utilise ses propres outils de navigateur. Aucun navigateur disponible : le dire à l'utilisateur, livrer sans captures et marquer A4 et E6 « non vérifié ».

1. Servir la cible en local (serveur statique ou commande `dev` du projet) ; ne jamais ouvrir l'export brut.
2. Pour chaque écran de `screens.md`, à **390, 768, 1280 et 1440** px de large : capture **pleine hauteur** (faire
   défiler et assembler si l'outil ne capture que la fenêtre). Ajouter la capture du premier écran seul (le pli).
3. Nommer `docs/design/captures/<écran>-<largeur>-<avant|apres>.png`. En Améliorer et Réparer, les captures
   « avant » sont prises à l'étape 1c, sur une copie servie de la source, et rangées dans la cible à l'étape 4.
4. Produire la planche **avant / après côte à côte** par écran et par largeur (`docs/design/captures/index.md` :
   tableau à deux colonnes d'images).
5. Corriger par lots : tout ce qu'une série de captures montre, puis une nouvelle série. Une capture recadrée ne
   prouve jamais qu'un élément manque : vérifier dans le code.
6. États : capturer au moins vide, chargement et erreur des écrans qui en ont.

## 5. Revue finale par un sous-agent neuf

Le sous-agent `critique` de revue finale est lancé **sans historique** (nouvelle conversation, aucune trace des
choix de l'agent principal). Il reçoit seulement : captures, `PRODUCT.md`, `DESIGN.md`, le `screen-brief.md` de
l'écran, les rapports `audit.md` et `qa.md`. Il écrit d'abord sa revue à l'œil, **puis** lit les rapports.

| Verdict | Sens |
|---|---|
| `recapture` | les captures ne permettent pas de juger (largeur manquante, état absent, rendu cassé) |
| `rebuild` | la direction n'est pas tenue : l'écran trahit le contrat de direction |
| `fix` | la direction tient, des corrections précises suffisent |
| `ship` | livrable : ≥ 85, A ≥ 24/30, aucun ❌ |

Règles : **≤ 8 corrections ordonnées** (la plus importante d'abord), chacune avec fichier, constat chiffré et
correction ; **2 tours au plus** en autonomie, puis la main revient à l'utilisateur ; l'agent principal n'adoucit
pas le verdict. **Un scan propre est un plancher, pas une preuve** : un audit sans constat ne remplace jamais la
revue à l'œil.

## Limites connues (non vérifié par l'outil)

- `design_color` : l'alpha d'une surface est ignoré ; une couleur hors gamut sRGB est ramenée dans le gamut (clamp).
- `design_tokens` : les fichiers `.vue`, `.svelte` et `.astro` sont lus comme du texte brut (l'audit le signale « non vérifié ») ; `var()` avec repli et zéro sans unité peuvent être comptés deux fois.
- `design_check` : `<label>` sur plusieurs lignes ; emoji hors des plages U+1F000–1FAFF, U+2600–27BF et U+2B00–2BFF (flèches U+2190–21FF, par exemple) ; dans U+2600–27BF et U+2B00–2BFF, un symbole affiché en texte par défaut (coche ✓ ✔, croix ✗ ✘, étoile ★ ☆) sans U+FE0F n'est pas compté ; sur-titres stylés seulement en CSS (capitales espacées avant un titre, sans classe parlante) ; une police réflexe nommée dans `DESIGN.md` ou `brand.md`, même pour l'écarter, n'est plus signalée ; transitions des `.drawer` ; polices `@font-face` ; `type={'email'}` ; Tailwind `group-` / `peer-focus-visible` ; valeurs `oklab()` non lues.
- `package` : `read_dts` prend la première interface ; DOC-NAME ne lit que les `.jsx` et `.d.ts` ; un `$type` posé à la racine n'est pas hérité ; les noms `@scope` sont pris tels quels.
- `detect` : un dossier fait seulement de fragments est vu comme sans design.

## Sources

Les chemins `docs/…` ci-dessous désignent le dossier de recherche du projet (`design-to-dev-evolution/docs/`), hors du paquet publié.

- `docs/02-references/ADN-commun.md` §5 (garde-fous G-01 à G-16) et §6 (grille, notes des références).
- `docs/04-synthese.md` §4 (arbitrages 2, 3, 4, 7, 8, 9), §5.6 à §5.8.
- Analyses `docs/03-skills/impeccable.md` (tics, regroupements, revue neuve, verdict en 4 mots, « plancher »),
  `design-taste-frontend.md` (sur-titres, crème beige-laiton, textes creux, cartes égales),
  `web-design-guidelines.md` (règles statiques d'accessibilité), `emil-design-eng.md` (règles de mouvement),
  `design-mobile-apps.md` (capture pleine hauteur).
- Dépôts amont : github.com/pbakaus/impeccable, github.com/leonxlnx/taste-skill,
  github.com/vercel-labs/web-interface-guidelines, github.com/emilkowalski/skills,
  github.com/designed-by-ai/skills. Idées reformulées, aucun fichier copié.
