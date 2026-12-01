# Brief d'écran — {{ECRAN}}

> Contrat de direction d'un écran (environ 150 mots pour les 6 blocs). Rempli avant de construire l'écran, relu par
> la revue finale. Il reste dans `docs/design/briefs/` : ne jamais le recopier dans le code livré (commentaires,
> attributs `data-*`, données structurées).

| Champ | Valeur |
|---|---|
| Route | `{{ROUTE}}` |
| Plateforme | web · dashboard · iOS · Android · desktop |
| Mode visiteur | Persuader · Opérer · Lire · Vivre |
| Action primaire (une seule) | À compléter |
| Cadrans variété / mouvement / densité | _ / _ / _ (préréglage : `design-directions.md` §5) |

## Contrat de direction

1. **Thèse** — l'idée unique que l'écran doit faire comprendre, en une phrase.
2. **Monde** — d'où vient le langage visuel (famille A–D, scène physique, matériaux), et ce qu'il refuse.
3. **Histoire** — l'ordre dans lequel le visiteur découvre les choses, du premier regard à l'action.
4. **Premier écran** — ce que montre la partie visible sans défiler ; ce qu'on retient une heure après.
5. **Forme** — structure, densité, hiérarchie, signature réutilisée ; composants du paquet utilisés.
6. **Fin** — critères de « fini » : revu (captures 390 / 768 / 1280 / 1440), documenté dans `DESIGN.md`. Non revu
   et non documenté = non fini.

## États

| État | Contenu prévu |
|---|---|
| Vide | À compléter |
| Chargement | squelette à la forme du contenu |
| Erreur | message qui nomme le problème et la sortie |
| Dense | 1 000+ éléments, textes très longs |
| Succès | À compléter |

## Mouvement

Ce qui s'anime, pourquoi (un des 5 buts) et avec quel token ; ce qui ne s'anime pas. Défaut : rien.
