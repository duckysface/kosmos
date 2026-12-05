# Grille de QA design — {{NOM}}

Relevé du {{DATE}}. La part mesurable est calculée sur le code et les tokens ; les critères « à noter » sont
laissés à la revue (sous-agent critique). Un sous-critère que l'outil n'a pas pu mesurer ne rapporte aucun point :
il est marqué « non vérifié » et sort du total mesuré. Barème : `references/design-qa.md` (grille /100).
Les seuils des sous-critères « (heuristique) » ont été calibrés sur les graines, ils ne sont pas fixés par la spécification.

## Notes

| # | Critère | Max | Note | Détail |
|---|---|---|---|---|
{{TABLEAU}}

## Total

- Statut : **{{STATUT}}**{{STATUT_DETAIL}}
- Total partiel : **{{PARTIEL}}**
- Non vérifié : {{NON_VERIFIE}}
- Reste à noter : {{RESTE}}
- Détail : esthétique mesurée {{ESTHETIQUE}}, accessibilité mesurée {{A11Y}}

## À noter par la revue

{{A_NOTER}}

## Seuils

- ≥ 85 et A ≥ 24 : livrable
- 75–84 : à polir
- 60–74 : fragile
- < 60 : à réparer
