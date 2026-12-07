# {{COMPOSANT}}
Quoi / quand : {{une phrase : ce que fait le composant et quand le préférer à un autre}}.
Exemple : `<{{COMPOSANT}} variant="primary" size="md">Créer un projet</{{COMPOSANT}}>`
Variantes : {{primary · secondary · ghost}} ; tailles {{sm 34 px · md 42 px · lg 52 px}} (valeurs générées depuis les tokens).
Interdit : {{deux variantes primary dans la même vue}} ; {{couleur ou rayon hors tokens}}.
Listes déroulantes et curseurs : partir de `tokens/base.css` (liste et curseur déjà stylés) ; jamais une liste de sélecteurs qui mêle `::-webkit-…` et `::-moz-…` (une règle par moteur) ; `::picker(select)` seulement dans `@supports (appearance: base-select)` (references/design-craft.md § 3.1).
