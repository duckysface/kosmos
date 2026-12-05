# Parcours design : Créer, Améliorer, Réparer

À lire dès que le parcours n'est pas `organiser`. Le squelette reste celui de la skill (étapes 0 à 9) ; les
parcours ajoutent seulement des **sous-étapes lettrées**, journalisées sous l'étape parente : `1c` audit design,
`5b` paquet design system, `6c` QA design. Aucune étape numérotée en plus.

Commandes : écrites `kosmos design …`. Tant que l'alias `kosmos` n'existe pas, taper
`node bin/cli.js design …` (ou `kosmos design …`) avec les mêmes arguments.

## 1. Choisir le parcours (étapes 0–1)

| Signal relevé par `scan` ou dans la demande | Parcours suggéré | Confirmé dans |
|---|---|---|
| Aucun écran, seulement un brief, un logo, des contenus | `creer` | question groupée de l'étape 0 |
| Écrans présents + « moderniser », « plus pro », « ça fait IA » | `ameliorer` | idem |
| Écrans présents + ❌/⚠️ design (contraste, focus, hex en dur) | `reparer` | idem |
| Écrans présents, demande de rangement seulement | `organiser` (défaut) | idem |

Quand un design existe, `scan` l'audite pour suggérer le parcours : au moins un ❌ d'accessibilité → `reparer`, sinon au moins 3 constats de style générique (slop) → `ameliorer`, sinon `organiser` ; la raison chiffrée est dans `design.parcours_raison` (« audit impossible » si l'audit échoue). La demande de l'utilisateur l'emporte.

Le parcours ne change pas le **mode** (rapide par défaut, complet sur demande). Il s'écrit dans `etat.md` avec la
lecture design d'une ligne : « Je lis ceci comme : <type> pour <public>, ton <ambiance>, famille <A–D> ».

## 2. Parcours Créer (brief → `DESIGN.md`)

| Étape | Ce qu'on fait | Commande / fichier | Point de validation |
|---|---|---|---|
| 0 Cadrage | Question groupée enrichie : plateforme(s) ; public et situation ; action principale ; **mode visiteur** par surface (Persuader / Opérer / Lire / Vivre) ; charte ou logo imposés ; références aimées et à éviter ; gestes (glisser, feuilles) ? ; personnalité de mouvement (net ou doux). Aucune question de couleur ou de police ici. | lecture design dans `etat.md` | réponse de l'utilisateur |
| 1 Inventaire | Les **entrées** seulement (brief, logo, charte, textes, photos). Rien à appliquer : pas de source à copier. | `detect_project.py scan` | — |
| 2 Sous-agents | `art-director` (3 directions max, chacune ancrée sur une famille A–D, + standard de la catégorie, contrôle des clusters IA) ; `motion` ; `a11y` ; `screens` (liste d'écrans avec états vide / chargement / erreur / dense). | `design-agents.md` | — |
| 3 Plan + validation | Directions présentées avec un aperçu (planche de tokens + 1 écran clé). Sous-agent `marque` (`brand.md`, contrastes calculés) lancé **après la validation de la direction**, jamais avant : il travaille sur la direction choisie. | `decision` du choix | **choix et accord explicites avant toute génération** |
| 4 Génération | Graine de tokens, composants (3 fichiers chacun : `.jsx`, `.d.ts`, `.prompt.md` ; en stack Rust : `.rs` Leptos + `.prompt.md`, voir `design-package.md`), écrans dans `design-system/ui_kits/<plateforme>/` (leur seule place), contenu réaliste (pas de lorem, placeholders honnêtes). Mémoire `.agents/`. | `kosmos design seed --famille <a\|b\|c\|d> --name <Nom> --out <scratchpad>/graine` (dossier vide ou inexistant : écrit `design-system/`, `DESIGN.md`, `docs/design/brand.md`), copie dans la cible ; après une retouche de `tokens.json` : `kosmos design build <cible>/design-system/tokens.json --split --out <cible>/design-system` (réécrit `tokens/*.css` et `base.css` comme la graine ; un fichier retouché à la main, sans l'en-tête `kosmos:tokens`, est gardé et signalé, code 1) ; pour une interface native ou Rust : `kosmos design build <cible>/design-system/tokens.json --out <cible>/design-system/build --targets rust` (`theme.rs`, constantes pour Leptos, Dioxus, egui ou Slint) ; seulement si une API native est imposée : `--targets swift,kotlin` (`Theme.swift`, `Theme.kt`) ; ce dossier est ignoré par l'audit | — |
| 5 Fichiers racine | `DESIGN.md` (graine), `brand.md`, `PRODUCT.md`, `docs/design/screens.md` (mode visiteur, action primaire, états, mouvement par écran), un `screen-brief.md` par écran clé. **5b** paquet. | `templates/design/*` ; `kosmos design package <cible>/design-system --write` | — |
| 6 Fondations + 6c | Fondations inchangées, puis **6c QA design** : audit, QA, captures 390 / 768 / 1280 / 1440, revue par un sous-agent neuf. | `kosmos design audit <cible> --tokens <cible>/design-system/tokens.json` puis `kosmos design qa <cible>` | verdict `ship` ou corrections (2 tours max) |
| 7–8 | Inchangées (mode complet). | — | — |
| 9 Clôture | `DESIGN.md` **régénéré depuis le code** livré : le bloc des valeurs (entre `<!-- kosmos:tokens:start -->` et `<!-- kosmos:tokens:end -->`) par la commande, le reste relu à la main (l'en-tête YAML n'est pas régénéré). Refus de clore sous **85/100** ou accessibilité **< 24/30**, ou avec un ❌ design ouvert. | `kosmos design doc <cible>` (aperçu) puis `kosmos design doc <cible> --write` ; `kosmos design qa <cible>` | note finale dans `etat.md` |

Règles propres à Créer :
- Les tokens `tokens.json` (DTCG) font foi ; le CSS est généré. Un composant ne lit que des rôles (`var(--color-…)`).
- Les données de démonstration sont autorisées si elles sont **étiquetées** comme telles ; prix, clients,
  chiffres et avis ne sont **jamais inventés** (placeholder « À confirmer »).
- Le paquet n'est pas livré s'il échoue G-01 à G-04, G-07 ou G-09 (`design-qa.md`).

## 3. Parcours Améliorer (critique → passes ciblées)

| Étape | Ce qu'on fait | Commande / fichier | Point de validation |
|---|---|---|---|
| 0–1 + 1c | Inventaire, puis **1c** audit de l'existant (tokens implicites, règles anti-slop, accessibilité) et captures « avant » aux 4 largeurs. | `kosmos design tokens <source> --out <scratchpad>/tokens-extraits.json` ; `kosmos design audit <source> --out <scratchpad>/audit-avant.md` | — |
| 2 Sous-agents | `critique` (Nielsen /40, verdict de spécificité, P0–P3) ; `gout` (anti-slop) ; `motion` (tableau Avant / Après / Pourquoi). | `design-agents.md` | — |
| 3 Plan + validation | Passes ordonnées **par risque croissant** : typo → espacement et rythme → couleur → mouvement → layout / hero. Chaque correction classée : token manquant · cas isolé · incohérence de concept · défaut local. | plan + liste « ne change jamais » (§5) | **accord explicite** ; exception « redessiner » tracée (§6) |
| 4 Application | Dans la **cible** ; les originaux gardés dans `prototypes/` pour l'avant / après. « Affiner préserve, refondre remplace » : jamais les deux dans la même passe. | `preprod_log.py changement` | — |
| 6c | Audit + QA + captures « après », tableau d'écart par règle et par critère. | `kosmos design audit <cible>` ; `kosmos design qa <cible>` | verdict de la revue neuve |

Tokens en Améliorer : extraire ceux de l'existant (`kosmos design tokens <source> --out <scratchpad>/tokens-extraits.json`) puis compléter à la main les rôles manquants (surfaces, texte, bordure de champ, focus), ou partir du preset de la famille la plus proche (`kosmos design seed --famille <a|b|c|d> --name <Nom> --out <scratchpad>/graine`) et y reporter les valeurs mesurées.

Leviers de la passe « calmer » : saturation ramenée à 70–85 %, une à trois graisses en moins, déplacements de
10–20 px au lieu de 40. Passe « épurer » : 1–2 couleurs de marque + neutres, 1 famille, 3–4 tailles, 2–3 graisses,
une seule action primaire. Passe « amplifier » : renforcer ce que le système possède déjà, rien de neuf sans accord.

## 4. Parcours Réparer (audit → ✅/⚠️/❌ → corrections)

| Étape | Ce qu'on fait | Commande / fichier | Point de validation |
|---|---|---|---|
| 1c | Audit → rapport au format ✅/⚠️/❌/non vérifié : garde-fous calculés G01–G05 et G07–G09 (contraste, bordure de champ, focus, couleurs via tokens, variables définies, mouvement réduit, échelles, texte ≥ 12 px), règles d'accessibilité et anti-bouillie statiques, couverture des tokens. G06 et G10 à G16 sont non vérifiés par l'outil : sous-agents `a11y` et `gout`. | `kosmos design audit <source> --out <scratchpad>/audit.md` (puis `docs/design/audit.md` dans la cible) | — |
| 2 Sous-agents | `a11y` (ce qui demande un jugement) ; `tokens` (fusion des valeurs proches, tokens manquants). | `design-agents.md` | — |
| 3 Plan + validation | Chaque ❌/⚠️ → une correction chiffrée : gris minimal calculé, bordure de champ, double anneau de focus, bloc reduced-motion, token à créer. **Correction ≠ refonte** : l'apparence reste. | plan | **accord explicite** |
| 4 Application | Dans la cible, chaque fichier touché tracé. | `preprod_log.py changement --action MODIFIÉ` ; `changements.md` | — |
| 6c | Ré-audit : écart avant / après **par règle** (nombre de constats). | `kosmos design audit <cible> --strict` ; `kosmos design qa <cible>` | aucun ❌ restant |

Le parcours Réparer ne touche ni la marque ni la mise en page : il corrige les défauts mesurés (gain attendu de
11 à 18 points sur la grille sans changer l'apparence).

## 5. Ne change jamais sans accord (Améliorer et Réparer)

| Élément | Pourquoi |
|---|---|
| URL et slugs | liens entrants, référencement |
| Libellés de navigation | repères des utilisateurs habitués |
| Champs de formulaire (nom, ordre, type) | intégrations, autoremplissage, backend |
| Logo et marque (y compris une couleur imposée, même violette) | propriété du client |
| Textes légaux, mentions, cookies | obligation juridique |
| Événements d'analytics et identifiants de test | mesures et tests existants |

Toute modification d'un de ces éléments = une ligne `decision` avec l'accord de l'utilisateur.

## 6. Exception « redessiner », tracée

La règle générale de la skill reste : un écran abouti est réutilisé, jamais redessiné. En Améliorer (et, plus
rarement, en Réparer) un écran peut être redessiné **seulement** après accord explicite, tracé avant l'étape 4 :

```
python scripts/preprod_log.py decision --dir <scratchpad>/memoire-preprod --step 3 \
  "Redessiner l'écran <route>" --why "<défaut constaté, chiffré>" \
  --alt "affiner sans redessiner" --by "utilisateur"
```

Après l'étape 4, viser `--dir <cible>/.agents/memory`. Sans cette ligne, l'agent affine seulement. L'original est
conservé dans `prototypes/` et la capture « avant » dans `docs/design/captures/`.

## 7. Où écrire quoi

| Fichier | Contenu | Parcours |
|---|---|---|
| `PRODUCT.md` | vérité produit, jamais de visuel (`templates/design/PRODUCT.md`) | Créer (Améliorer si absent) |
| `DESIGN.md` | système visuel ; graine avant code, régénéré à l'étape 9 | tous |
| `brand.md` | charte : valeur + rôle + repli + règles | Créer |
| `docs/design/screens.md` | route, mode visiteur, action primaire, états, mouvement | tous |
| `docs/design/briefs/<écran>.md` | contrat de direction (`templates/design/screen-brief.md`) | Créer, Améliorer |
| `docs/design/audit.md`, `qa.md` | rapports des commandes (écrits dans le dossier seulement s'il a déjà `.agents/`, `DESIGN.md` ou `docs/design/` ; sinon dossier temporaire, sauf `--out` ou `--write`) | tous |
| `docs/design/captures/` | captures avant / après | Améliorer, Réparer, Créer (6c) |

## Sources

Les chemins `docs/…` ci-dessous désignent le dossier de recherche du projet (`design-to-dev-evolution/docs/`), hors du paquet publié.

- Synthèse du projet : `docs/04-synthese.md` §4, §5.1 à §5.4.
- `docs/02-references/ADN-commun.md` §5 (garde-fous) et §6 (grille).
- Analyses `docs/03-skills/impeccable.md` (passes, « affiner préserve »), `design-taste-frontend.md` (leviers
  par risque, liste « ne change jamais »), `extract-design-system.md` (extraction avant correction).
- Dépôts amont : github.com/pbakaus/impeccable, github.com/leonxlnx/taste-skill,
  github.com/arvindrk/extract-design-system. Idées reformulées, aucun fichier copié.
