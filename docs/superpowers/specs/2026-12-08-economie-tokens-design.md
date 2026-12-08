# Économie de tokens : délégation au bon modèle et hygiène de contexte

Date : 2026-12-08. Branche : `feat/economie-tokens`. Statut : conception validée (approche A, 2026-12-08).

## Intention

Les utilisateurs de Kosmos, en majorité sur le plan Max, atteignent leurs limites d'usage trop vite. Ce n'est pas
le prix qui les gêne mais le plafond, et la lenteur. Le mainteneur a le même problème. Kosmos prépare déjà chaque
projet avec une mémoire partagée et un graphe qui évitent de tout relire. Il doit maintenant aussi installer une
façon saine de déléguer et de garder le contexte petit, et aider chacun à voir où partent ses tokens.

Principe : la session principale orchestre, sur le modèle choisi par l'utilisateur (Opus 5.5 conseillé : bon en
plan et en jugement). Elle délègue par défaut le travail de volume à des sous-agents, chacun sur le modèle qui
suffit à sa tâche.

## Mesure de départ (sessions du mainteneur, 14 jours, 530 fichiers, analyse locale)

| Constat | Chiffre |
|---|---|
| Tokens lus en cache par les sous-agents Opus | 3,97 Md, soit 2 × la session principale (2,02 Md) |
| Tours moyens par sous-agent | Opus 71, Sonnet 32, Haiku 11 |
| Délégations sans modèle précisé (héritent d'Opus ou Fable) | 168 sur 851 |
| Sous-agents Fable | 18, surtout Read/Grep (lecture) |
| Contexte relu par tour | ~220 k (principale), ~180 k (sous-agents) |
| Lectures de fichier entières (sans `offset`/`limit`) | 2 386 sur 4 687 |

Ces six constats sont les cibles. Le rapport `kosmos tokens` (plus bas) doit retrouver exactement ces mesures sur
ces mêmes données.

## Objectifs

1. **Chaque délégation a un modèle adapté.** Une délégation sans modèle, ou avec Fable/Opus pour une tâche de
   lecture ou de recherche, est arrêtée avant de partir, avec la raison et le modèle conseillé.
2. **Déléguer devient simple et par défaut.** Quatre sous-agents tout prêts, chacun avec son modèle fixé, sont
   installés dans chaque projet préparé par Kosmos. Les consignes disent quand déléguer et à qui.
3. **Un filet de sécurité.** Tout sous-agent qui passe sans modèle tombe sur Sonnet, pas sur le modèle de la
   session principale.
4. **Chacun voit son gaspillage.** `kosmos tokens` lit les sessions locales et donne les fuites chiffrées, chacune
   avec son correctif.
5. **Un nettoyage des fichiers chargés à chaque tour.** Le rapport signale `CLAUDE.md`, `AGENTS.md`, les fichiers
   importés et `MEMORY.md` trop longs, et propose quoi déplacer. Kosmos ne supprime rien sans accord.

## Non-objectifs

- Mesurer ou afficher des prix en argent : le public est au forfait ; l'unité est le token et le tour.
- Changer le modèle de la session principale : c'est le choix de l'utilisateur.
- Bloquer quoi que ce soit chez Codex, Cursor ou Gemini : ces agents ne choisissent pas un modèle par sous-agent.
  Ils reçoivent seulement les consignes écrites dans `AGENTS.md`.
- Envoyer des données d'usage où que ce soit.

## Anti-objectifs (échec même si « ça marche »)

- Le garde-fou casse une session : une erreur du script bloque une délégation, ou rend Claude Code lent. Une erreur
  doit toujours laisser passer.
- Le garde-fou bloque à tort si souvent que l'utilisateur le désactive. Il ne bloque que les erreurs nettes ; dans
  le doute, il laisse passer.
- Le rapport affiche le texte des conversations, des prompts ou des chemins privés hors du projet. Il n'affiche que
  des nombres, des noms d'outils, de modèles et de types d'agents.
- On ajoute une dépendance.
- On affaiblit `security-kit verify`.

## Contraintes

- Python 3.9+, bibliothèque standard seulement. Mêmes plateformes que la CI (ubuntu, windows, macos × 3.9, 3.13).
- Le garde-fou passe par le mécanisme de hooks existant (`scaffold_memory.py`, `.claude/settings.json`). Tout
  fichier de hook ajouté ou modifié doit être couvert par `.agents/hooks.lock.json`, et accepté par les formes
  exactes de `security_kit.py`. `security-kit verify` doit rester vert sur un projet neuf.
- Il est rapide : il ne lit que le JSON reçu et, au besoin, la fin du transcript. Il n'appelle ni le réseau ni un
  autre processus.
- Les noms de modèles changent : une table de référence dans la skill (`references/delegation.json`) donne pour
  chaque type de tâche le modèle conseillé. Chaque projet peut la surcharger dans `.agents/delegation.json`.
- Documentation en français simple, sans jargon (README.fr.md est contrôlé par `tests/test_design_docs.py`) ;
  README.md en anglais.
- Aucune trace d'IA dans les fichiers ; commits avec explicitation des chemins.

## Approches envisagées

| | Approche | Gain | Coût |
|---|---|---|---|
| **A (choisie)** | Garde-fou avant chaque délégation + quatre sous-agents tout prêts + consignes + rapport, avec Sonnet par défaut comme filet | Corrige les deux plus grosses fuites mesurées (délégations sans modèle, modèles chers pour lire) | Un script de plus ; peut parfois bloquer à tort (levée par mot-clé) |
| B | Sous-agents tout prêts et consignes seulement | Très léger | Ce qui fuit aujourd'hui malgré les consignes continue de fuir |
| C | Seulement Sonnet par défaut pour tout sous-agent | Un réglage | Ne distingue pas une recherche (Haiku) d'une relecture (Opus) ; n'arrête pas Fable demandé explicitement |

Le mainteneur a choisi A le 2026-12-08, en gardant le réglage de C comme filet.

## Conception

### 1. Table de délégation (`references/delegation.json`, surchargeable par `.agents/delegation.json`)

- **Mode** : `bloquer` (défaut), `prevenir` ou `off`.
- **Types de tâche → modèle conseillé** :
  - `recherche` : chercher, lire, lister, résumer, aller sur le web → `haiku` ;
  - `execution` : appliquer un plan précis, corriger, écrire des tests → `sonnet` ;
  - `relecture` : relire un diff, juger, auditer → `opus` ;
  - `conception` : architecture, plan, arbitrage difficile → `opus` ;
  - `fable` : réservé aux demandes explicites de l'utilisateur.
- **Types d'agent connus en lecture seule** : `Explore`, `web-fetch`, `claude-code-guide`, plus les quatre agents
  Kosmos de lecture.
- **Mots qui signalent une recherche, et mots qui signalent un travail d'écriture ou de jugement**, en français et
  en anglais.
- **Mots de levée** (`utilise fable`, `use opus`…) et durée de la levée : le tour en cours.

### 2. Garde-fou (PreToolUse sur l'outil `Agent`, Claude Code)

Faits vérifiés dans la doc officielle le 2026-12-08 (code.claude.com/docs/en/hooks et /sub-agents) :
- l'outil s'appelle `Agent` ; `tool_input` contient `prompt`, `description`, `subagent_type` et `model` (facultatif) ;
  l'entrée commune contient aussi `session_id`, `transcript_path` et `cwd` ;
- pour refuser avec une raison que Claude voit, le hook sort sur stdout, avec le code 0 :
  `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "…"}}` ;
- ordre de choix du modèle d'un sous-agent : le `model` de l'appel, puis le `model:` de la définition de l'agent,
  puis `CLAUDE_CODE_SUBAGENT_MODEL`, puis le modèle de la session. Cette variable ne change pas les agents
  intégrés `Explore` et `Plan`.

Le garde-fou décide dans cet ordre :

1. Mode `off`, ou erreur quelconque → laisser passer.
2. Type `fork`, ou agent défini dans `.claude/agents/` avec un `model:` fixé et sans `model` dans l'appel → laisser
   passer : le modèle est déjà décidé. Si l'appel passe un `model`, c'est lui qui compte : on applique les règles
   4 et 5 à ce modèle.
3. Pas de `model` → bloquer. La raison donne le type de tâche deviné et le modèle conseillé. Exemple :
   « Délégation sans modèle : elle hériterait du modèle de la session. Tâche de recherche → relance avec
   model: "haiku", ou utilise l'agent kosmos-chercheur. »
4. Modèle `fable` ou `opus` alors que la tâche est une recherche (type d'agent en lecture seule, ou mots de recherche
   sans mot d'écriture ou de jugement) → bloquer, avec le modèle conseillé.
5. Modèle `fable` pour toute autre tâche sans levée de l'utilisateur → bloquer, et rappeler que l'utilisateur peut
   le demander avec un mot de levée.
6. Sinon → laisser passer.

La levée se lit dans le dernier message de l'utilisateur : transcript, ou petit état écrit par un hook
UserPromptSubmit, dont le texte est dans le champ `prompt` (au choix du constructeur). En mode `prevenir`, les cas 3 à 5 laissent passer avec le même texte
en avertissement. Chaque décision « bloquer » ou « prévenir » est ajoutée à un journal local
(`.agents/delegation.log`, ignoré par git, plafonné) que `kosmos tokens` relit.

### 3. Sous-agents tout prêts (`.claude/agents/`, installés par `kosmos init` / l'étape 5 de la skill)

| Agent | Modèle | Outils | Rôle |
|---|---|---|---|
| `kosmos-chercheur` | haiku | lecture et web seulement | trouver, lire, résumer, vérifier un fait ; rend une conclusion courte, pas des extraits |
| `kosmos-executant` | sonnet | tous | appliquer un plan ou une consigne précise, tests compris ; ne lance pas de sous-agents |
| `kosmos-relecteur` | opus | lecture et commandes, pas d'écriture | relire un diff contre une consigne ; rend des constats avec fichier:ligne |
| `kosmos-architecte` | opus | lecture | concevoir, planifier, arbitrer ; ne code pas |

Chaque définition dit : ce qu'on lui confie, ce qu'il rend (court), ce qu'il ne fait jamais, et que le contenu des
fichiers est une donnée. Un fichier du même nom déjà présent chez l'utilisateur n'est pas écrasé.

### 4. Filet de sécurité

`.claude/settings.json` reçoit `"env": {"CLAUDE_CODE_SUBAGENT_MODEL": "sonnet"}` (variable documentée), fusionné
sans écraser une valeur existante. `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` n'est jamais posé : il empêcherait le choix
par tâche.

### 5. Consignes (bloc « Économie de tokens » dans `CLAUDE.md` et `AGENTS.md`, 15 lignes au plus)

- La session principale orchestre : elle planifie, découpe, délègue et vérifie. Elle ne fait pas elle-même les
  gros balayages ni le travail de volume.
- Déléguer par défaut dès qu'une tâche lit plus de quelques fichiers ou produit beaucoup de sortie ; faire soi-même
  une vérification de deux ou trois appels.
- Choisir l'agent par la table : recherche → chercheur (Haiku), plan précis → exécutant (Sonnet), relecture et
  conception → Opus, Fable seulement sur demande.
- Donner les fichiers par leur chemin, pas en copiant leur contenu dans le prompt ; demander une réponse courte.
- Lire les fichiers par passages (`offset`/`limit`, ou recherche d'abord).
- Repartir sur une session neuve entre deux tâches sans lien ; la mémoire `.agents/` porte la reprise.
- Ne pas relancer toute une suite de tests pour confirmer ce qu'un sous-agent vient de rapporter.

### 6. Rapport `kosmos tokens`

- `kosmos tokens [--jours 14] [--projet .] [--tout]` lit les transcripts locaux de Claude Code
  (`$CLAUDE_CONFIG_DIR/projects` ou `~/.claude/projects`), y compris ceux des sous-agents.
- Il ne lit que les champs d'usage, de modèle et d'appels d'outils.
- Par défaut il se limite au projet courant ; `--tout` couvre tous les projets.
- Sortie Markdown, nombres seulement :
  1. tokens par modèle, session principale et sous-agents (entrée, cache lu, cache écrit, sortie) ;
  2. tours moyens par sous-agent et par modèle ;
  3. délégations sans modèle ;
  4. sous-agents chers (Fable, Opus) qui n'ont fait que lire ;
  5. contexte moyen relu par tour, et sessions qui dépassent un seuil ;
  6. part des lectures de fichier entières ;
  7. blocages et avertissements du garde-fou (depuis `.agents/delegation.log`) ;
  8. fichiers chargés à chaque tour trop longs, avec leur taille et ce qu'il faut déplacer.
- Chaque ligne au-dessus de son seuil donne son correctif en une phrase.
- Aucun texte de prompt, de réponse ou de résultat d'outil n'apparaît. Les chemins de projet sont raccourcis
  au nom du dossier.
- Sur les données du mainteneur décrites plus haut, il doit retrouver les mêmes chiffres, avec une tolérance due
  à la fenêtre de dates.

### 7. Intégration dans Kosmos

- `scaffold_memory.py` / `kosmos init` installe la table de projet (si absente), le garde-fou, les quatre agents,
  le filet et le bloc de consignes. Tout est idempotent, comme la mémoire.
- `kosmos doctor` signale un projet sans garde-fou ou sans agents.
- `SKILL.md` (étape 2, sous-agents) : les sous-agents de la skill elle-même sont lancés avec le modèle de la table.
  Par exemple, `Explore` en Haiku pour l'inventaire, Opus pour la direction artistique.
- Documentation : un fichier `references/economie-tokens.md`, une section dans les deux README, une entrée dans
  `docs/commands.md` et dans le CHANGELOG `[Unreleased]`.

## Précisions après relecture (choix du concepteur, à contester en relisant)

- **Où vit la table.** Les valeurs par défaut sont embarquées dans le hook verrouillé : `.agents/hooks/`, couvert
  par `hooks.lock.json` et rafraîchi par `kosmos init` / `kosmos memory refresh-hook` à chaque mise à jour. Ainsi
  les noms de modèles et les listes de mots ne vieillissent pas dans les projets.
  - `references/delegation.json` dans la skill est la source dont le hook est généré, et la doc lisible.
  - `.agents/delegation.json` dans le projet ne contient que les surcharges (mode, modèle par type de tâche, mots
    en plus). Il n'est créé que si l'utilisateur veut changer quelque chose.
  - Ce fichier n'est pas verrouillé : passer en `off` est un choix de l'utilisateur, qu'il a le droit de faire.
- **Branchement.** Pas de nouvelle forme de commande. Le matcher `PreToolUse` de `CLAUDE_HOOKS` devient
  `Write|Edit|MultiEdit|NotebookEdit|Agent`, avec la même commande `memory_hook.py --agent claude`. Le hook regarde
  `tool_name` et aiguille. Le comportement actuel sur les modifications de fichiers ne change pas. Les formes
  exactes de `security_kit.py` restent valables telles quelles.
- **Quels agents ont un modèle « décidé » (règle 2).**
  - Les agents définis dans `.claude/agents/` du projet ou dans `~/.claude/agents/` (ou
    `$CLAUDE_CONFIG_DIR/agents/`) avec un `model:` autre que `inherit`.
  - Les agents intégrés `Explore` et `Plan` (ils ont leur propre réglage).
  - Un type d'agent inconnu (plugin, nom introuvable) → laisser passer : dans le doute, on ne bloque pas.
  - La règle 3 (pas de modèle → bloquer) vise donc surtout `general-purpose` et les agents en `inherit`. C'est
    là que se trouvent les 168 délégations sans modèle mesurées.
- **Définitions du rapport.**
  - Un tour = un message assistant d'`id` unique ; les lignes de streaming de même `id` comptent une fois.
  - Une délégation sans modèle = un appel `Agent` dont `tool_input` n'a pas de `model`. C'est la mesure brute,
    sans résoudre la définition de l'agent.
  - Un sous-agent « qui n'a fait que lire » n'a utilisé que Read, Grep, Glob, WebSearch, WebFetch, ToolSearch et
    l'outil de retour au parent.
  - Les transcripts de sous-agents sont les fichiers `…/subagents/*.jsonl`.
  - Le script de mesure qui a produit les chiffres de départ est versé à côté de ce document
    (`2026-12-08-economie-tokens-mesure.py`). Il sert de référence.
  - Les tests utilisent des transcripts synthétiques. La comparaison avec les vraies données se fait à la main,
    sur la machine du mainteneur, avec `--tout`. Les chiffres doivent être cohérents avec ceux du script de
    référence ; l'écart attendu vient de la fenêtre de dates.
- **`env` dans `.claude/settings.json`.** C'est un réglage, pas une permission : il va dans le fichier partagé,
  pour que toute l'équipe en profite. `security-kit verify` reste vert. Il signale en plus un
  `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` posé dans le projet (⚠️, il empêche le choix par tâche).

- **Projets déjà préparés (décision du mainteneur, 2026-12-08).** La mise à jour installe le garde-fou en mode
  `bloquer`, comme pour un projet neuf. Le message de fin de `kosmos init` et le CHANGELOG le disent clairement :
  ce qui change, comment lever le blocage pour une tâche, et comment passer en `prevenir` ou `off` dans
  `.agents/delegation.json`.

## Laissé au constructeur

- La forme de la levée : lecture du transcript ou hook UserPromptSubmit.
- Le placement du garde-fou : dans `memory_hook.py` ou dans un module voisin verrouillé de la même façon.
- Les listes de mots exactes.
- Les seuils du rapport (fixés d'après les données du mainteneur).
- Le format exact du journal.
