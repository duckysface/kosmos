# Directions : ADN, familles, modes visiteur, couleur, cadrans

À lire aux étapes 0 à 3 de Créer, et à l'étape 2 d'Améliorer. Ce fichier fixe **ce qui ne bouge pas** (l'ADN,
tiré de 5 références éditoriales et sobres) et **ce qu'on choisit** (famille, mode visiteur, stratégie couleur,
cadrans). Cible par défaut : famille A, sobre et éditoriale, au niveau des meilleures références.

## 1. L'ADN commun (24 règles, valeurs de départ)

Chaque famille respecte ces règles ; seules les variables du §2 changent. « Corrigé » = la valeur est relevée
pour l'accessibilité, là où les références échouaient.

| Règle | En une ligne |
|---|---|
| ADN-01 Neutres d'abord | Rampe de 12 à 17 gris d'une seule teinte faible (chroma < 2 %) ; neutres ≥ 90 % de la surface. |
| ADN-02 Une couleur d'action, ou aucune | Au plus 1 accent, ≤ 5 % de la surface, achromatique permis ; plein pour le CTA, pâle ailleurs (clair : 50 + texte 700 ; sombre : alpha 12–16 %). |
| ADN-03 Couleur = signal | 2 à 5 couleurs de statut, un seul rôle documenté chacune ; aucun décor coloré dans le contenu (halo d'ambiance ≤ 35 % d'alpha). |
| ADN-04 Trois niveaux de texte | Fort ≥ 15:1 (sombre) / ≥ 16:1 (clair), corps ≥ 9:1, secondaire **≥ 4,5:1 sur la surface la plus claire où il apparaît** (corrigé) ; un 4e niveau seulement pour décor, désactivé, placeholder. |
| ADN-05 Surfaces par paliers | 3 à 7 surfaces espacées de 1,02 à 1,2:1 ; chaque état (survol, sélection) = +1 palier ; texte jamais en noir ou blanc purs. |
| ADN-06 Une sans + sa mono | 1 sans pour l'UI + 1 mono pour données, identifiants, compteurs ; une display permise comme variable de style. |
| ADN-07 Peu de graisses | UI en 400 / 500 / 600 ; ≥ 700 seulement pour une display assumée ; 2 graisses couvrent ≥ 85 % des textes. |
| ADN-08 Tracking proportionnel | −0,01em à 24 px → −0,035 / −0,045em au-delà de 40 px ; 0 sur le corps ; +0,04 à +0,08em sur les capitales (+0,14em en mono). |
| ADN-09 Capitales rares | Libellés de groupe, en-têtes de colonne, sur-titres, 10–11 px ; jamais une phrase ni un bouton. |
| ADN-10 Corps petit, échelle courte | Application : corps 13–14 px, 80 % des textes entre 11 et 15 px, **plancher 12 px** (corrigé) ; site : corps 15–17 px ; 8 à 10 tailles, aucun demi-pixel. |
| ADN-11 Chiffres tabulaires | `tabular-nums` sur valeurs, montants, compteurs ; idéalement global sur `body`. |
| ADN-12 Rayons emboîtés | Contrôle < carte < conteneur ; intérieur = extérieur − marge (22 − 6 = 16) ; ≤ 6 tokens + `full`, 0 valeur hors échelle. |
| ADN-13 Pilule pour le petit interactif | Puces, filtres, badges, avatars, segments actifs en `999px`. |
| ADN-14 Filets plutôt qu'ombres | Bordures toujours 1 px, filets à 1,1–1,4:1 du fond ; ombre ≤ 0,04 d'opacité sur le posé ; ombres larges réservées au flottant. |
| ADN-15 Pas de bordure décorative | Aucune bordure > 1 px ni latérale colorée ; au plus 1 dégradé fonctionnel. |
| ADN-16 L'app dans une carte | Barre latérale 248–264 px (repliée 68–88) + un panneau principal arrondi 20–36 px, posé à 6–12 px. |
| ADN-17 Largeur bornée | Contenu 1 100–1 320 px (app), 1 240 px (site) ; texte courant 40–46ch (jamais au-delà de 65ch). |
| ADN-18 Une action primaire par vue | Un seul CTA plein par écran ; le reste en secondaire, ghost ou lien. |
| ADN-19 Espacement dense et régulier | Pas de 2 puis 4 px ; en app 65–85 % des gaps entre 6 et 14 px, padding de carte 16–28, lignes 44–48. |
| ADN-20 Une courbe, peu de durées | 1 courbe de sortie forte, 2 à 4 durées entre 120 et 420 ms (révélation ≤ 900), déplacement 2–8 px, appui .96–.98 ou rien. |
| ADN-21 Mouvement réductible | `prefers-reduced-motion` traité **au niveau des tokens de durée** (corrigé : obligatoire). |
| ADN-22 Tokens en 2 couches | Primitives (`--gray-*`, `--space-*`, `--fs-*`) puis rôles (`--color-surface-*`, `--color-text-*`…) ; les composants ne lisent que les rôles. |
| ADN-23 Une fiche courte par composant | `.prompt.md` de 3 à 8 lignes : quoi et quand, 1 exemple, variantes + tailles, 1–2 interdits. |
| ADN-24 Contenu honnête et sobre | Casse de phrase, ni emoji ni point d'exclamation dans l'UI, placeholders explicites (« À confirmer », « Photo à fournir »). |

## 2. Les 4 familles (étape 0 → preset de l'étape 4)

| | A — Noir pilule éditorial | B — Console graphite | C — Atelier clair | D — Éditorial papier |
|---|---|---|---|---|
| Rôle | produit premium, sombre, signé par une display | outil d'opérateur, dense et neutre | métier clair, calme, lisible longtemps | vitrine aérée, typographie d'affiche |
| Pour quoi | app grand public premium, hub, outil créatif, mobile + desktop | PaaS, monitoring, admin technique | SaaS métier, back-office, espace client | site vitrine, landing, marque de service, portfolio |
| Preset | `templates/design/presets/famille-a.tokens.json` | `…/famille-b.tokens.json` | `…/famille-c.tokens.json` | `…/famille-d.tokens.json` |
| Thème | sombre (`#000` → `#333`, 5 surfaces) | sombre (`#050505` → `#2f2f2f`) | clair zinc (`#F3F3F4`, `#F7F7F8`, `#FFF`) | clair chaud (papier `#F4F3F0`, encre `#0F1115`) |
| Accent | achromatique `#f2f2f2` + texte noir | aucun ; CTA inverse `#ededed` | bleu `#2563EB`, surtout en pâle | bleu nuit `#0A3161`, ≤ 5 % |
| Display | grotesque large **italique 800–900** sur 15–25 % des textes (titres, KPI, états actifs) | aucune | aucune, titres fins 40/400 | sans 500 géante (clamp 48–104), un mot en 300 |
| Rayons | badge 6 · 14 · carte 24 · conteneur 36 · contrôles pilule | 6 · 8 · 10 · 14 · 20 · 999 | 6 · 8 · 10 · 12 · 16 · 22 · full | 4 · 10 · 18 · 28 · 40 · 999 |
| Cartes / filets | cartes sans ombre | filets, pas de cartes | cartes + ombres teintées très faibles | filets, ombres « chuchotées » rares |
| Densité | dense (corps 13, gaps 6–14) | très dense (corps 13, lignes 48) | moyenne-haute (corps 14) | aérée (corps 16–17, sections clamp 72–152) |
| Échelle titre / corps | 3× (héros 4×) | 1,8–2× | 3× | ≈ 7× |
| Mouvement | `(.32,.72,0,1)` ; 160 / 260 / 420 ; appui .92–.98 | `(.2,.7,.2,1)` ; 120 / 180 ; couleur seulement | `(.2,.7,.2,1)` ; 150 / 180–280 ; appui .98 | `(.22,1,.36,1)` ; 160 / 320 / 640 / 900 |
| Signature | display italique sur les états actifs | traits fins répétés (ticks, jauges) | titre de coque + 4 points 2×2 | sur-titres `/ Libellé`, index `01`, splits asymétriques |

Les valeurs exactes (contrastes déjà vérifiés, surfaces interdites à un rôle) sont dans les presets : ne jamais les
recopier à la main, partir du preset. Libres dans toutes les familles : polices (en gardant leur rôle), teintes de
signal (1 couleur = 1 rôle), valeurs des paliers (en gardant les écarts), largeur de barre latérale dans la
fourchette, motif, icônes. **Interdit** : reprendre les noms, logos, polices exactes ou visuels des références.

## 3. Modes visiteur (un par surface, pas par produit)

| Mode | Surfaces | Ambition | Questions au cadrage |
|---|---|---|---|
| Persuader | landing, tarifs, page de marque | maximale : le design est le produit | qui doit agir ? que doit-il croire ? quelles preuves réelles ? |
| Opérer | app, dashboard, admin | lisibilité, conventions ; la marque vit dans les détails | quelle tâche ? quelles infos ? quels états ? à quelle fréquence ? |
| Lire | docs, articles, aide | compréhension d'abord | quelle question du lecteur ? quelle structure ? |
| Vivre | portfolio, galerie, expérience | l'œuvre mène, l'interface s'efface | qu'est-ce qui mène ? |

La landing d'un outil reste « Persuader » même si l'app est « Opérer ». Le mode est noté par écran dans
`screens.md` et dans le `screen-brief.md`.

## 4. Stratégie couleur (choisie avant les couleurs)

| Stratégie | Définition | Quand | Famille naturelle |
|---|---|---|---|
| Retenue | neutres teintés + 1 accent ≤ 5 % (ADN-02) | défaut ; Opérer, Lire | A, B, C, D |
| Engagée | une couleur saturée couvre **30–60 %** de la surface | Persuader avec une marque forte | D adaptée |
| Palette pleine | 3–4 rôles couleur nommés, chacun justifié | données riches, marque multicolore | C adaptée |
| Immersion | la surface **est** la couleur | Vivre, campagne, page d'événement | à justifier |

Clair ou sombre se décide par **une phrase de scène physique** (qui regarde, où, sous quelle lumière), jamais par
habitude de la catégorie. Hors Retenue, l'écart à l'ADN-01/02 est écrit dans `DESIGN.md` avec sa raison.

## 5. Cadrans : variété, mouvement, densité (1 à 10)

| Cadran | 1–3 | 4–7 | 8–10 |
|---|---|---|---|
| Variété (symétrie → composition libre) | grille symétrique, paddings égaux | décalages, ratios d'image mêlés, titres à gauche | asymétries franches, grands vides |
| Mouvement (statique → cinématique) | survol et appui seulement | transitions d'état + entrées discrètes en cascade | révélations au défilement, un moment signé |
| Densité (galerie → cockpit) | sections très aérées | rythme moyen | paddings serrés, filets, pas de cartes, chiffres tabulaires obligatoires |

| Préréglage | Variété | Mouvement | Densité |
|---|---|---|---|
| Vitrine / landing | 8 | 6 | 4 |
| Dashboard | 4 | 3 | 7 |
| Mobile | 5 | 4 | 5 |
| Desktop | 4 | 3 | 6 |

Les préréglages dashboard, mobile et desktop sont une proposition de l'analyse `design-taste-frontend.md` §6, « à valider », pas des valeurs de la skill d'origine ; vitrine 8 / 6 / 4 reprend sa valeur de base.

Lecture des mots d'ambiance (valeurs absolues variété / mouvement / densité, d'après `design-taste-frontend.md` §3.1) :
« minimaliste, calme, Linear » → 5–6 / 3–4 / 2–3 ; « premium » → 7–8 / 5–7 / 3–4 ;
« confiance, public, réglementé » → variété 3–4, mouvement 2–3, densité 4–5. Refonte « préserver » : mêmes valeurs que l'existant,
mouvement +1 au plus. Garde-fous : dès variété ≥ 4, tout layout asymétrique repasse en une colonne sous 768 px ;
mouvement > 3 impose le bloc `prefers-reduced-motion` ; si mouvement > 4, la page doit vraiment bouger, sinon
redescendre à 3. Les cadrans sont notés dans `screen-brief.md`.

## 6. Arbitrages fixés (synthèse §4)

| # | Sujet | Règle |
|---|---|---|
| 1 | Taille du corps | Site, landing : 16–17 px. Application, dashboard : 13–14 px, **plancher 12 px** (11 px toléré en capitales espacées ≥ +0,06em). Champ de saisie mobile : 16 px. |
| 2 | Sur-titres (kickers) | ≤ 1 pour 3 sections ; au-delà ⚠️, jamais bloquant. |
| 3 | Violet | ⚠️ en Créer s'il n'est pas justifié ; **ignoré** si la marque existante l'impose (Améliorer, Réparer). |
| 4 | Polices réflexes | Liste fusionnée en ⚠️ (`design-qa.md` §2), avec porte de sortie motivée (marque, accessibilité). Geist n'y est pas. Les familles ne reprennent jamais les polices exactes des références. |
| 5 | Moment du `DESIGN.md` | Version **graine** avant le code, **régénérée** depuis le code à l'étape 9. |
| 6 | Durées | Tokens `--dur-1..4` = 120 / 180 / 260 / 420 ms par défaut, sortie = entrée − 20 %, une seule courbe de sortie par famille (les presets peuvent décaler les durées dans la fourchette ADN-20). |
| 11 | Verre, matériaux translucides | Mobile et desktop seulement, toujours avec repli `prefers-reduced-transparency` ; ⚠️ sur dashboard ; jamais sur un site par réflexe. |
| 12 | Interdits dogmatiques (carrousels, splits alternés, « une section = 1–2 écrans ») | Non repris : ce sont des choix, pas des défauts. |

## Sources

Les chemins `docs/…` ci-dessous désignent le dossier de recherche du projet (`design-to-dev-evolution/docs/`), hors du paquet publié.

- `docs/02-references/ADN-commun.md` §2 (ADN-01 à 24) et §3 (familles A–D, variables).
- `docs/04-synthese.md` §4 (arbitrages 1–6, 11, 12).
- Analyses `docs/03-skills/impeccable.md` (modes visiteur, stratégie couleur, scène physique),
  `design-taste-frontend.md` (cadrans, préréglages, inférence par mots), `apple-design.md` (matériaux).
- Dépôts amont : github.com/pbakaus/impeccable, github.com/leonxlnx/taste-skill (versions « cadrans »),
  github.com/emilkowalski/skills. Idées reformulées, aucun fichier copié.
