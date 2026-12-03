---
name: "{{NOM}}"
famille: "{{FAMILLE}}"
source: design-system/tokens.json
colors:
  surface-page: "{role.surface.page}"
  text-strong: "{role.text.strong}"
  text-body: "{role.text.body}"
  text-muted: "{role.text.muted}"
  border-field: "{role.border.field}"
  accent-fill: "{role.accent.fill}"
  accent-fg: "{role.accent.fg}"
  focus-ring: "{role.focus.ring}"
typography:
  display: "{type.family.display}"
  ui: "{type.family.ui}"
  mono: "{type.family.mono}"
  sizes: {{TAILLES}}
  weights: {{GRAISSES}}
spacing:
  scale: {{ESPACES}}
radius:
  scale: {{RAYONS}}
motion:
  ease: "{motion.ease}"
  durations: ["{motion.dur-1}", "{motion.dur-2}", "{motion.dur-3}", "{motion.dur-4}"]
---

# {{NOM}} — système de design

> GRAINE — régénérer à l'étape 9. Ce fichier est une base de départ issue de la famille {{FAMILLE}} : il décrit
> les tokens du preset, pas encore le produit. Après la construction des écrans, le régénérer à partir du code
> livré. La source de vérité reste `design-system/tokens.json`.

## 1. Vue d'ensemble

À rédiger : la personnalité du produit en une phrase, trois adjectifs, le public et les plateformes visées.
Famille de départ : **{{FAMILLE}}**.

## 2. Couleurs

Les rôles pointent des primitives (`design-system/tokens/colors.css`) ; les composants ne consomment que les rôles.
Contrastes mesurés sur les surfaces de la famille :

{{MATRICE}}

## 3. Typographie

Trois familles : titres, interface, chiffres/code, chacune avec un repli système nommé. Les familles du preset sont
à choisir (`<à choisir>`) avant la livraison. Plancher de texte : 12 px. Chiffres tabulaires sur tout le corps.

## 4. Espacement et layout

Échelle d'espacement en pas de 4 px ; points de rupture `--bp-mobile` et `--bp-wide`. Aucune valeur d'espacement
hors échelle.

## 5. Forme et profondeur

Rayons nommés par usage (badge, contrôle, carte, bloc, panneau). Ombres rares, sobres ; la profondeur vient
d'abord des surfaces. Anneau de focus : `var(--focus-ring)` ({{FOCUS}}), jamais supprimé sans équivalent.

## 6. Composants

À documenter au fil des écrans : pour chaque composant, états (repos, survol, actif, focus, désactivé), tokens
utilisés, variantes. Un composant n'invente pas de couleur ni de rayon.

## 7. Mouvement

Une courbe (`--ease-out`), quatre durées (`--dur-1` à `--dur-4` : {{DUREES}}). États (survol, appui, ouverture
d'un menu) entre 120 et 420 ms ; révélations ≤ 900 ms. Animer `transform` et `opacity`.
Sous `prefers-reduced-motion`, les durées tombent à 1 ms.

## 8. À faire / À éviter

À faire :

- Utiliser les rôles (`--color-*`), jamais une couleur en dur.
- Vérifier chaque nouvelle paire texte/surface (4,5:1 ; 3:1 pour grand texte et bordures de champ).
- Garder un focus visible au clavier.

À éviter :

- Couleur en dur, rayon ou espacement hors échelle.
- `transition: all`, durées > 500 ms pour un état ; révélations ≤ 900 ms ; effets de rebond.
- Texte de moins de 12 px, texte `muted` sur une surface interdite par la famille.

## 9. Valeurs des tokens

<!-- kosmos:tokens:start -->
{{TOKENS}}
<!-- kosmos:tokens:end -->
