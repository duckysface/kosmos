# Charte de marque — {{NOM}}

> GRAINE. Gabarit de départ (famille {{FAMILLE}}) à compléter avec le client ; la prose explique, les tokens font
> foi (`design-system/tokens.json`).

## 1. En-tête

- Marque : {{NOM}}
- Personnalité (une phrase) : à rédiger
- Trois adjectifs : à choisir
- Public : à préciser
- Plateformes visées : à préciser

## 2. Couleurs

Primitives (palette brute) et rôles sémantiques (fond, surface, texte, texte secondaire, bordure, accent, texte
sur accent, focus, succès, alerte, erreur, info), en clair et en sombre selon le thème de la famille. Hiérarchie
des accents : primaire, secondaire, tertiaire. Contrastes mesurés sur les surfaces de la famille :

{{MATRICE}}

## 3. Typographie

| Usage | Famille choisie | Repli système |
|---|---|---|
| Titres | à choisir | `system-ui, sans-serif` |
| Texte | à choisir | `system-ui, sans-serif` |
| Chiffres et code | à choisir | `ui-monospace, monospace` |

Échelle de tailles, graisses et interlignage : voir `design-system/tokens/typography.css`. Règle de bascule : à
partir de 24 px (ou 18,66 px en graisse 700 et plus), le texte est « grand » et passe avec 3:1.

## 4. Règles d'application

- Un seul accent dominant par écran ; les autres accents restent sous 10 % de la surface.
- Texte jamais en couleur d'accent sur fond clair sauf ratio mesuré d'au moins 4,5:1.
- Aucune couleur hors des rôles ; toute nouvelle paire est mesurée avant d'être utilisée.

## 5. Logo et imagerie

- Fichiers : à fournir (SVG de préférence).
- Zone de protection et taille minimale : à définir.
- Interdits : déformer, recolorer hors palette, poser sur un fond sans contraste.
- Style d'icônes et de photos : à préciser.

## 6. Ton rédactionnel

Trois à cinq règles, avec un exemple à faire et un exemple à éviter pour chacune. À rédiger avec le client.

## 7. Licences

| Police ou ressource | Licence | Crédit requis |
|---|---|---|
| à compléter | à vérifier | à préciser |

## 8. Fichiers machine-lisibles

- `design-system/tokens.json` (format DTCG) : source de vérité.
- `design-system/styles.css` et `design-system/tokens/*.css` : variables CSS générées.
- `DESIGN.md` : description du système pour les agents.
