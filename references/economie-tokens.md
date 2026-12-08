# Économie de tokens : déléguer au bon modèle

La session principale orchestre sur le modèle choisi par l'utilisateur : elle planifie, découpe, délègue et vérifie. Le travail de volume part chez des sous-agents, chacun sur le modèle qui suffit à sa tâche. Kosmos installe dans chaque projet Claude Code un garde-fou, quatre agents, un filet de sécurité, des consignes et un rapport local.

## Table : tâche, modèle conseillé

Source : `references/delegation.json`. Le projet peut surcharger les modèles dans `.agents/delegation.json`.

| Type de tâche | Modèle | Quand |
|---|---|---|
| `recherche` | `haiku` | chercher, lire, lister, résumer, aller sur le web |
| `execution` | `sonnet` | appliquer un plan précis, corriger, écrire des tests |
| `relecture` | `opus` | relire un diff, juger, auditer |
| `conception` | `opus` | architecture, plan, arbitrage difficile |

Fable n'est jamais choisi seul : il faut que l'utilisateur le demande.

Le type est deviné dans cet ordre : type d'agent en lecture seule (`Explore`, `web-fetch`, `claude-code-guide`, `kosmos-chercheur`) donne `recherche` ; sinon un mot de relecture ou d'analyse (relis, review, audit, analyse, explique, pourquoi, compare, cause racine…) donne `relecture` ; sinon un mot d'action (corrige, implémente, fix, write…) donne `execution` ; sinon un mot de conception (conçois, architecture, planifie…) donne `conception` ; sinon un mot de recherche **dans la description** donne `recherche` (les mots du long corps du prompt ne comptent pour la recherche que si la description est vide) ; sinon `execution`. Les mots seuls « design », « plan » et « critique » ne déclenchent rien.

## Les quatre agents installés (`.claude/agents/`)

| Agent | Modèle | Outils | Rôle |
|---|---|---|---|
| `kosmos-chercheur` | `haiku` | lecture et web | trouver, lire, résumer ; rend une conclusion courte |
| `kosmos-executant` | `sonnet` | tous | appliquer une consigne précise, tests compris |
| `kosmos-relecteur` | `opus` | lecture et commandes, pas d'écriture | relire un diff ; constats avec fichier:ligne |
| `kosmos-architecte` | `opus` | lecture | concevoir, planifier, arbitrer ; ne code pas |

Un fichier du même nom déjà présent n'est pas écrasé.

## Garde-fou (Claude Code, avant chaque délégation)

Le hook `PreToolUse` sur l'outil `Agent` lit l'appel et refuse, avec la raison et le modèle conseillé, dans trois cas : pas de modèle (le modèle n'est pas choisi explicitement) ; Opus ou Fable pour une simple recherche ; Fable sans demande de l'utilisateur. Les agents qui ont déjà un `model:` fixé, `fork`, et `Explore` ou `Plan` lancés sans `model:` passent. Le moindre doute ou la moindre erreur laisse passer.

Modes, dans `.agents/delegation.json` (clé `mode`) :
- `bloquer` : défaut, la délégation est refusée ;
- `prevenir` : elle passe avec le même texte en avertissement ;
- `off` : le garde-fou ne fait rien.

Chaque blocage ou avertissement est ajouté à `.agents/delegation.log` (ignoré par git, plafonné).

### Lever un blocage

- Pas de modèle : passer `model:` dans l'appel, ou utiliser un agent `kosmos-*`.
- Opus sur une recherche, ou Fable : l'utilisateur écrit « utilise opus » ou « utilise fable » dans sa demande (aussi « use … », « avec … », « with … » suivi du modèle ; liste complète dans `references/delegation.json`, clé `levee`). Valable pour ce message seulement.
- Sinon : `"mode": "prevenir"` ou `"off"` dans `.agents/delegation.json`.

## Filet de sécurité

`.claude/settings.json` reçoit `"env": {"CLAUDE_CODE_SUBAGENT_MODEL": "sonnet"}` : un sous-agent sans modèle tourne en Sonnet, pas sur le modèle de la session. Une valeur déjà posée n'est pas écrasée. `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` n'est jamais posé (il empêcherait le choix par tâche) ; `security-kit verify` le signale s'il y est.

## Consignes écrites

Un bloc « Économie de tokens » (marqueurs `kosmos:tokens`) est ajouté à `AGENTS.md` (règles valables pour tous les agents) et à `CLAUDE.md` (lignes propres à Claude Code : agents, garde-fou, levée). Il tient en quelques lignes : orchestrer, déléguer par défaut, choisir le modèle par la table, passer les fichiers par leur chemin, lire par passages, repartir sur une session neuve entre deux tâches sans lien.

## Rapport : `kosmos tokens`

`kosmos tokens [--jours N] [--projet DIR] [--tout] [--json]` lit les sessions locales de Claude Code (sous-agents compris) et donne des nombres, jamais de texte : tokens par modèle (session principale et sous-agents séparés), contexte moyen par tour de chacun, tours par sous-agent, délégations sans modèle, sous-agents chers qui n'ont fait que lire, contexte relu par tour, part des lectures de fichier entières, blocages du garde-fou, fichiers chargés à chaque tour trop longs. Chaque ligne au-dessus de son seuil donne son correctif. Rien n'est envoyé nulle part ; Kosmos ne supprime rien sans accord.

## Pour la skill elle-même

Les sous-agents lancés par Kosmos suivent la table : inventaire avec `Explore` en `haiku`, analyse du design en `opus`.

## Limites

- Codex, Cursor, Gemini CLI et Copilot ne choisissent pas un modèle par sous-agent : rien n'y est bloqué, ils lisent seulement les consignes d'`AGENTS.md`.
- Les agents intégrés `Explore` et `Plan` ont leur propre réglage : sans `model:` dans l'appel, ils échappent au filet `CLAUDE_CODE_SUBAGENT_MODEL` et au garde-fou ; avec un `model:`, le garde-fou les juge comme n'importe quel appel (Opus sur une recherche `Explore` est refusé).
- Un type d'agent inconnu (plugin) passe : dans le doute, on ne bloque pas.
- Une session déjà ouverte garde les anciens réglages : en relancer une après la mise à jour.

## Mettre à jour un projet déjà préparé

`kosmos init . --update` met tout à jour : matcher du garde-fou, quatre agents, filet, consignes, et le hook avec son verrou s'il n'a pas été modifié à la main. S'il l'a été (ou si `security-kit verify` signale encore ❌ sur le hook), lancer ensuite `kosmos memory refresh-hook .`, qui remet le hook et `delegation.py` de cette version et les verrouille. Le projet passe en mode `bloquer`. Avant la mise à jour, `security-kit verify` signale le hook comme différent : c'est attendu, lancer `kosmos init . --update`.
