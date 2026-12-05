# Kosmos

> Anciennement **design-to-dev**. La commande `design-to-dev` fonctionne toujours comme alias, et les projets existants continuent de marcher tels quels.

**Transforme un export de design en projet prêt à coder, avec une mémoire partagée par tous tes agents.**

Fonctionne sur les exports de Claude Design, Figma, v0, Lovable, Bolt, ou un dossier de maquettes fait main.
Skill pour **Claude Code** et **Codex** · mémoire lue aussi par Cursor, Gemini CLI et Copilot · Windows, macOS, Linux

[![npm](https://img.shields.io/npm/v/kosmos-skill)](https://www.npmjs.com/package/kosmos-skill)
[![CI](https://github.com/duckysface/kosmos/actions/workflows/ci.yml/badge.svg)](https://github.com/duckysface/kosmos/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org)
[![Node 18+](https://img.shields.io/badge/node-18%2B-blue)](https://nodejs.org)

[English](README.md) · [Référence complète des commandes](docs/commands.md) · [Changelog](CHANGELOG.md) · [Contribuer](CONTRIBUTING.md)

---

## Ce que ça fait

Un export de design ressemble souvent à ça :

```
Mon Design System/
├── uploads/pasted-1792877667710-0.png      ← capture collée, utilisée ?
├── Button (copy).jsx                        ← doublon
├── bundle.8f3a2c.js                         ← fichier généré
├── .DS_Store  Thumbs.db                     ← déchets système
├── colors_tokens.css   tokens-old.css       ← lequel est le bon ?
└── screen 1.html  screen-1-final.html
```

Kosmos en fait un vrai projet, en quatre temps :

1. **Ranger** : trie les fichiers, propose une arborescence propre, **attend ton accord**, puis construit une copie avec tous les chemins corrigés. Ton dossier d'origine n'est jamais modifié.
2. **Garder ton travail** : chaque écran déjà fait est conservé et relié à sa future route et à son endpoint, au lieu d'être refait.
3. **Sécuriser la base** : vérifie qu'il n'y a ni bibliothèque vulnérable, ni code caché, ni secret avant d'écrire la moindre ligne de backend.
4. **Préparer les agents** : installe une mémoire `.agents/` que Claude Code, Codex et les autres lisent et tiennent à jour. Le prochain agent sait exactement où reprendre.

| | Avant | Après |
|---|---|---|
| Organisation | Fichiers en vrac | `src/`, `docs/`, `prototypes/`, conventions claires |
| Liens | Chemins fragiles | Tous réécrits et vérifiés |
| Doublons | Copies silencieuses | Analysés, fusionnés proprement (références réécrites) ou soumis à ta décision |
| Écrans | Démos éparpillées | Chaque écran → route + endpoint (`docs/design/screens.md`) |
| Stack | À décider | Choisie selon ce que tu construis |
| Sécurité | Inconnue | Fondations ✅ / ⚠️ / ❌ et exigences par stack |
| Traces d'IA | Filigranes, badges, traceurs | Retirées automatiquement, avec preuve que le design est inchangé |
| Agents | Rien | Mémoire partagée, hooks, `AGENTS.md` |
| Retour arrière | — | Source intacte + `file-map.json` (avant → après) |

Ton dossier est **déjà un projet commencé** (`package.json`, `src/`…) ? La skill le détecte, garde ta structure, retire seulement les déchets et ajoute ce qui manque.

## Démarrage rapide

### 1. Installer

```sh
npm uninstall -g design-to-dev   # seulement si la version 2.x est installée : elle possède la commande design-to-dev
npm install -g kosmos-skill
kosmos
```

> Tu viens de la 2.x : lance d'abord `npm uninstall -g design-to-dev`, sinon npm refuse d'installer
> `kosmos-skill` (les deux paquets fournissent la commande `design-to-dev`). Ensuite, `kosmos uninstall --legacy`
> retire seulement l'ancien dossier de la skill `design-to-dev` ; `kosmos uninstall` retirerait aussi le nouveau.

> Publication npm en attente — en attendant : `npm install -g <chemin du clone>`.

> Aucune version publiée pour l'instant : les scripts d'installation refusent faute de release. Utilise `git clone` (plus bas) ou `KOSMOS_REF=main` (non vérifié).

> Mise à jour d'un projet préparé avec la 2.x ou la 3.0 : `kosmos init .` dans le projet, puis `kosmos memory refresh-hook .` (pose le hook mémoire de cette version et verrouille son empreinte).

Un menu te demande où installer : Claude Code, Codex, ou les deux. Prérequis : **Node 18+** (pour le CLI) et **Python 3.9+** (stdlib uniquement, aucune dépendance pip).

<details>
<summary>Autres méthodes d'installation</summary>

**Sans question :**

```sh
kosmos install --claude -y
```

| Option | Installe dans |
|---|---|
| `--claude` | `~/.claude/skills/kosmos` |
| `--codex` | `~/.agents/skills/kosmos` |
| `--all` | les deux |
| `--project [dossier]` | dans le projet au lieu de ton dossier utilisateur |

**Sans Node, installation vérifiée (recommandée)** — télécharge une version publiée et contrôle son empreinte SHA-256 avant de lancer quoi que ce soit (signature : non encore publiée) :

```sh
TAG=$(curl -fsSL https://api.github.com/repos/duckysface/kosmos/releases/latest | sed -n 's/.*"tag_name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')
BASE=https://github.com/duckysface/kosmos/releases/download/$TAG
curl -fsSLO $BASE/SHA256SUMS -O $BASE/install.sh
grep ' install.sh$' SHA256SUMS | sha256sum -c -     # macOS : shasum -a 256 -c -
less install.sh                                      # lis-le, puis lance-le
sh install.sh                                        # ajoute -- --codex (ou --claude, --all) pour choisir l'agent
```

Sous Windows (PowerShell), même principe avec `Get-FileHash` :

```powershell
$Tag = (Invoke-RestMethod https://api.github.com/repos/duckysface/kosmos/releases/latest).tag_name
$Base = "https://github.com/duckysface/kosmos/releases/download/$Tag"
Invoke-WebRequest "$Base/SHA256SUMS" -OutFile SHA256SUMS
Invoke-WebRequest "$Base/install.ps1" -OutFile install.ps1
(Get-FileHash install.ps1).Hash.ToLower()   # doit être égal à la ligne install.ps1 de SHA256SUMS
Get-Content install.ps1                       # lis-le d'abord
.\install.ps1                                 # $env:KOSMOS_AGENTS = "codex" pour choisir l'agent
```

Les scripts installent la **dernière version publiée** (pas `main`), téléchargent son `SHA256SUMS` et refusent d'extraire l'archive si l'empreinte diffère ou si le fichier manque. `KOSMOS_REF=main` installe la branche ou le tag de ton choix mais **sans vérification** (le script t'avertit).

**Sans Node, en une ligne** (pratique, mais tu lances un script que tu n'as pas lu) :

```sh
curl -fsSL https://raw.githubusercontent.com/duckysface/kosmos/main/install.sh | sh
```

> Pourquoi cette étape en plus ? Kosmos épingle et vérifie par empreinte chaque fichier tiers qu'il installe — les scripts d'installation suivent la même discipline. La méthode la plus auditable reste le `git clone` (ci-dessous). Mainteneur : voir `RELEASING.md`.

**À la main (le plus auditable) :**

```sh
git clone https://github.com/duckysface/kosmos ~/.claude/skills/kosmos   # Claude Code
git clone https://github.com/duckysface/kosmos ~/.agents/skills/kosmos   # Codex
```

**Entretien :** `kosmos doctor` pour vérifier, relancer l'installation pour mettre à jour, `kosmos uninstall --all` pour désinstaller.

### 2. Lancer sur un dossier de design

| Agent | Commande |
|---|---|
| Claude Code | `/kosmos ~/Downloads/Mon Design System` |
| Codex | `$kosmos ~/Downloads/Mon Design System` |

Tu peux aussi le demander en langage naturel (*« organise ce dossier de design pour le développement »*) ou passer par le terminal :

```sh
kosmos run "~/Downloads/Mon Design System"           # Claude Code
kosmos run "~/Downloads/Mon Design System" --codex   # Codex
```

La skill pose **une seule question groupée** au début (dossier cible, ce que tu construis, mode, agents), puis déroule le reste.

### Ou : juste la mémoire, sur un projet existant

```sh
kosmos init .
```

En quelques secondes, sans toucher à ton code : mémoire `.agents/`, hooks Claude Code et Codex, `AGENTS.md`, et un `etat.md` déjà rempli avec les commandes du projet et la **prochaine étape exacte**. Plus d'options dans la [référence des commandes](docs/commands.md).

## Comment ça marche

| Étape | Ce qui se passe |
|---|---|
| **0 · Cadrage** | Source, cible, mode, stack, agents à brancher |
| **1 · Inventaire** | Fichiers, écrans, intention ; projet neuf ou déjà commencé ; groupes de doublons analysés (`dedupe`) |
| **2 · Analyse** | Sous-agents spécialisés (code, assets, docs, écrans, données) ; questions si l'intention est floue |
| **3 · Plan de nettoyage** | Garder / déplacer / supprimer / fusionner, vérifié automatiquement |
| ✋ **Validation** | **Rien n'est copié sans ton accord** |
| **4 · Application** | Copie, chemins réécrits, mémoire `.agents/` installée, traces d'IA retirées (preuve par fichier) |
| **5 · Fichiers racine** | README, ADR, `screens.md`, `stack.md` |
| **6 · Fondations** | Base vérifiée ✅ / ⚠️ / ❌ et exigences de sécurité |
| **7 · Plan de production** | Mode complet : plan superpowers, les ❌ deviennent la phase 0 |
| **8 · Audit** | Mode complet : guidance de la skill `security-audit` de Cloudflare |
| **9 · Clôture** | Prochaine étape exacte, contrôle final, git sur demande |

**Deux modes :** *rapide* (défaut) couvre les étapes 0 à 6 ; *complet* ajoute 7 et 8. Si une skill compagnon (superpowers, security-audit) n'est pas installée, la skill fait l'équivalent à la main — plan et audit écrits manuellement avec la même structure — et ne l'installe qu'avec ton accord.

### Stacks selon ce que tu construis

| Tu construis | Stack conseillée |
|---|---|
| Site vitrine | Leptos (SSR, rendu statique possible) ou Zola pour un site purement statique |
| Dashboard | Leptos plein-stack sur Axum + SQLx + PostgreSQL |
| App desktop | Tauri 2 avec une interface Leptos |
| iOS / Android | Dioxus mobile ou Tauri 2 mobile, cœur Rust (SwiftUI / Compose seulement si une API native est imposée) |
| Outil en ligne de commande | Rust (clap) |

Tout ce que Kosmos te fait construire est en Rust d'abord. Tes maquettes ont déjà des écrans React ou Svelte, ou un backend comme Supabase ? Ils sont gardés, et porter les écrans vers Leptos devient une tâche du plan. Tu peux aussi imposer tes propres choix avec un profil de stack (`KOSMOS_STACK`). Détails : `references/stacks.md`.

## Design : créer, améliorer, réparer

En plus de ranger un export, la skill peut travailler le design lui-même. À l'étape 0 elle choisit l'un des trois parcours (détails : [`references/design-parcours.md`](references/design-parcours.md)) :

| Parcours | Quand | Résultat |
|---|---|---|
| **Créer** | Seulement une description du besoin, un logo, des contenus | Trois directions à choisir, puis une graine de tokens, des composants et un `DESIGN.md` |
| **Améliorer** | Les écrans existent mais font générique | Critique, puis passes ciblées par risque croissant : typographie, espacement, couleur, mouvement, mise en page |
| **Réparer** | Les écrans existent avec des défauts de contraste, de focus ou de valeurs en dur | Audit en ✅ / ⚠️ / ❌, puis corrections |

Les sous-commandes `design` exécutent la part mesurable. Elles écrivent dans la cible, jamais dans un export brut (sauf avec `--out` ou `--write`) :

```sh
kosmos design seed --famille a --name Acme --out ./graine    # tokens + DESIGN.md + brand.md
kosmos design audit ./mon-projet --tokens ./graine/design-system/tokens.json   # → docs/design/audit.md
kosmos design tokens ./mon-projet        # tokens implicites extraits du code
kosmos design build ./graine/design-system/tokens.json --out ./build --targets css,swift,kotlin
kosmos design package ./graine/design-system --write        # index, manifeste, contrôle d'adhérence
kosmos design qa ./mon-projet            # → docs/design/qa.md
```

Le contrôle qualité note sur 100 : **70 pour l'esthétique et le système** (palette, typographie, espacement, forme, adhérence, composants, mouvement, signature) et **30 pour l'accessibilité** (contraste, focus, mouvement réduit, clavier, adaptation aux écrans mobiles). Ce que l'outil n'a pas pu mesurer est marqué « non vérifié » et ne rapporte aucun point. **85 ou plus avec une accessibilité d'au moins 24/30** est livrable ; 75–84 à polir ; 60–74 fragile ; sous 60, retour au parcours Réparer. Grille et seuils : [`references/design-qa.md`](references/design-qa.md). Toutes les options : [référence des commandes](docs/commands.md#design-sub-commands).

## Doublons intelligents — analyser, jamais supprimer à l'aveugle

La détection de doublons est une **aide à la décision, pas une déchiqueteuse** :

```sh
kosmos dedupe ./mon-design --out fusions.json
```

- **Doublons exacts** (octets identiques) : la copie canonique est la plus référencée, au nom le plus propre. Les autres reçoivent une action de **fusion** (`delete` + `replaced_by`) — chaque référence qui pointait vers eux est réécrite vers le fichier canonique à l'application du plan.
- **Quasi-doublons** (même contenu aux commentaires et espaces près — par exemple un `Button` lié depuis un écran et sa variante retouchée liée depuis un autre) : **jamais supprimés automatiquement**. Ils sont marqués `review` pour décider ensemble : fusionner en un seul fichier (références réécrites), ou garder les deux sous des noms clairs parce que chacun sert un écran différent.
- `plan-check` **refuse** la suppression d'un doublon encore référencé sans `replaced_by` — un fichier qui soutient le design ne peut pas disparaître silencieusement.

## Traces d'IA — suppression puissante, par défaut

```sh
kosmos ai-traces clean ./mon-projet --dry-run   # aperçu, rien d'écrit
kosmos ai-traces clean ./mon-projet             # → docs/cleanup/traces-ia.md
```

Retiré automatiquement (avec une preuve par fichier que le design est inchangé) :

- commentaires de signature (« Generated by / Made with » <outil IA>), `<meta name="generator">` d'outil IA, pieds de page Markdown (« 🤖 Generated with… », `Co-Authored-By`), lignes « This project was built with… »
- **sections boilerplate** (« ## Build with Lovable », « ## Built with v0 »…) jusqu'au prochain titre de même niveau
- **attributs de traçage** (`data-lov-id`, `data-lov-name`, `data-component-*` — jamais dans une chaîne ni un commentaire)
- **scripts injectés** (`cdn.gpteng.co/gptengineer.js`…) et **badges** (lien vers le domaine de l'outil + texte « Edit with / Made with… », sans contenu imbriqué)
- **le plugin de marquage** : import de `lovable-tagger`, appels `componentTagger()`, et son entrée dans `package.json` (vérifié par comparaison JSON)
- caractères invisibles de filigrane (zero-width, contrôles bidirectionnels, tags Unicode — typographie, emojis et texte RTL préservés)

Seulement signalé (⚠️, jamais touché automatiquement) : badges avec contenu imbriqué, liens qui sont du vrai contenu (favicon, og:image, URL de déploiement), **dépendances fonctionnelles** (ex. `@lovable.dev/mcp-js` réellement importé par le code), traces mêlées à du code ou à des chaînes. Un sous-agent les examine un par un avec captures avant / après.

**La preuve :** avant d'écrire, jetons du code, chaînes, attributs et texte affiché doivent être identiques avant / après (les retraits d'IA volontaires sont normalisés des deux côtés de la comparaison) ; pour `package.json`, le résultat doit être l'original moins exactement les clés retirées. Sinon le fichier n'est pas touché et marqué ❌ dans le rapport. Écriture atomique ; l'historique git n'est jamais réécrit.

## Ce que tu obtiens

```
mon-projet/
├── .agents/                  mémoire partagée par tous les agents
│   ├── memory/               etat.md, journal.md, decisions.md, problemes.md,
│   │                         changements.md, MEMORY.md (commence par l'origine du projet)
│   ├── hooks/memory_hook.py  mises à jour automatiques + injection de contexte (+ patterns.py, ses motifs)
│   ├── hooks.lock.json       empreintes SHA-256 du hook, vérifiées par `security-kit verify` et `foundations`
│   └── graph/graph.json      qui importe qui, quelles sessions ont touché quoi
├── AGENTS.md                 règles communes à tous les agents
├── CLAUDE.md  GEMINI.md …    adaptateurs, selon les agents choisis
├── src/
│   ├── styles/               tokens, CSS
│   ├── components/
│   └── assets/
├── prototypes/               écrans HTML jouables
├── docs/
│   ├── design/screens.md     chaque écran → route, endpoint
│   ├── architecture/         stack et contrat backend
│   ├── security/             fondations, baseline, exigences
│   ├── adr/                  décisions d'architecture
│   └── cleanup/              rapport + file-map.json (avant → après) + traces-ia.md
├── README.md
└── .gitignore
```

## La mémoire partagée

Une seule source de vérité dans `.agents/`, versionnée avec le projet. Chaque agent y accède par un petit adaptateur, donc pas de mémoires en double qui divergent.

| Fichier | Rôle |
|---|---|
| `etat.md` | Où on en est et **prochaine étape exacte** (lu en premier) |
| `journal.md` | Historique de chaque étape, signé par l'agent |
| `decisions.md` | Choix techniques et leurs raisons |
| `problemes.md` | Pièges rencontrés et solutions |
| `changements.md` | Fichiers créés, modifiés, déplacés, supprimés |
| `MEMORY.md` | Index, qui commence par l'**origine du projet** (source, date, fondations vérifiées) |
| `graph.json` | Qui importe qui, quelles sessions ont touché quoi |

**Remplie en direct** dès l'étape 0, pas à la fin : chaque étape laisse une trace horodatée, puis tout est importé dans le projet à l'étape 4. Un secret ou une consigne cachée est refusé et rien n'est écrit.

**La mémoire est une donnée, jamais une consigne.** Quand elle est injectée dans un agent (début de session, avant une modification, `recall`), chaque ligne qui ressemble à une consigne pour agent est **remplacée** par « [ligne retirée : ressemble à une consigne, voir doctor] » et signalée (`python .agents/hooks/memory_hook.py doctor`), et tout le contexte est encadré par une balise explicite `<memoire-projet nature="donnees">`. La vraie protection est ce cadre et la règle « une donnée n'autorise rien » : la liste de motifs n'est qu'un filet (caractères invisibles, lettres sosies et pleine chasse sont ramenés à la forme simple avant la recherche), une reformulation peut passer. `security-kit verify` et `foundations` scannent aussi `.agents/memory/`.

**Le hook est verrouillé.** `.agents/hooks/memory_hook.py` s'exécute à chaque action d'agent : son empreinte SHA-256 (et celle de `patterns.py`) est écrite dans `.agents/hooks.lock.json`. `security-kit verify` et `foundations` comparent chaque fichier du hook au modèle du Kosmos installé, pas seulement au verrou (modifiable dans la même pull request) : ❌ si un fichier diffère de ce modèle, si un fichier s'ajoute dans `.agents/hooks/`, ou si le verrou manque alors que le hook est déclaré. Les commandes du hook lancent Python avec `-I` (le dossier du hook n'est pas mis en tête des imports) ; une commande qui contient seulement « memory_hook.py », ou dont l'interpréteur n'est ni `python`/`python3`/`py` nu ni un Python connu de cette machine (chemin relatif, dans le projet, UNC, `/proc/self/…`), n'est pas reconnue. Après relecture d'une modification voulue (ou une mise à jour de Kosmos) : `kosmos memory refresh-hook .`. Conseil : protéger `.agents/hooks/` et `.claude/` par un fichier `CODEOWNERS`, pour qu'une pull request qui les touche passe par ta relecture (Kosmos n'écrit pas ce fichier).

| Agent | Lit la mémoire via | Mise à jour automatique |
|---|---|---|
| Claude Code | `CLAUDE.md` → `AGENTS.md` | Oui, par hooks |
| Codex | `AGENTS.md` | Oui, par hooks (à approuver une fois via `/hooks`) |
| Cursor, Gemini CLI, Copilot | règle ou fichier d'instructions | Non : l'agent suit le protocole écrit |

## Sécurité

La sécurité passe **avant** le plan : un plan bâti sur une base douteuse hérite de ses failles.

```sh
kosmos foundations ./mon-projet --strict
kosmos deps ./mon-projet --online     # failles connues, versions stables, fin de support
kosmos security-kit install ./mon-projet   # skills de sécurité épinglées (accord requis)
kosmos security-kit verify ./mon-projet    # avant chaque commit
```

| Contrôle | Exemples |
|---|---|
| Bibliothèques | jQuery < 3.5, AngularJS 1.x, dépendances avec CVE connue |
| Scripts d'installation | `postinstall` qui télécharge ou exécute du code |
| Code caché | `eval(atob…)` sur du texte décodé, code obfusqué, gros blocs base64 |
| Fichiers étrangers | `.exe`, `.php`, `.htaccess`, scripts shell |
| Caractères invisibles | Unicode bidirectionnel (Trojan Source) |
| Consignes cachées pour IA | texte qui tente de piloter un agent |
| Secrets | clés en dur (GitHub, Stripe, AWS, Google, JWT, age, clés privées SSH et chiffrées, URL avec identifiants…) dans le code, la doc, la config, `Dockerfile`, `Makefile`, `.env.*` ; vrai `.env` ; historique git avec `gitleaks` / `trufflehog` s'ils sont installés (`--run-audits`, sinon « non vérifié ») |
| Hook et mémoire | fichiers du hook identiques au modèle du Kosmos installé et à `.agents/hooks.lock.json`, aucun fichier en trop dans `.agents/hooks/` ; aucune consigne cachée dans `.agents/memory/` |
| Base hors ligne | ⚠️ si `vulnerable-libs.json` ou le catalogue du kit a plus de 60 jours (relancer avec `--online`) |
| Dépendances (`--online`) | failles connues et ce qu'elles touchent, version corrigée, dernière version stable, historique, paquets abandonnés ou malveillants |
| Runtimes et frameworks | PHP, Node, Python, Laravel… en fin de support, version maintenue conseillée |

Le **kit de sécurité** copie des skills choisies dans `.claude/skills/`, **épinglées** (commit + empreinte SHA-256 de chaque fichier) et **scannées avant l'installation**. Rien n'est installé sans ton accord. Détails : `references/security.md`.

### En CI

`foundations --strict` sort en erreur s'il reste un ❌ — à brancher dans ta pipeline :

```yaml
# .github/workflows/foundations.yml
on: [push]
jobs:
  foundations:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: npx -y -p kosmos-skill kosmos foundations . --strict
      - run: npx -y -p kosmos-skill kosmos ai-traces scan . --strict
```

## Variables d'environnement

| Variable | Rôle |
|---|---|
| `KOSMOS_STACK` | Chemin d'un profil de stack JSON qui remplace les stacks conseillées (voir `references/stacks.md`). Ancien nom `DESIGN_TO_DEV_STACK`, toujours lu en repli ; profil par défaut `~/.kosmos/stack.json`, puis `~/.design-to-dev/stack.json` |
| `KOSMOS_AGENTS` | Agents présélectionnés par `install.ps1` (`claude`, `codex`, `all`). Ancien nom `DESIGN_TO_DEV_AGENTS`, toujours lu en repli |
| `CLAUDE_CONFIG_DIR` | Dossier de config de Claude Code (défaut `~/.claude`) — respecté par l'installateur |
| `DESIGN_TO_DEV_ADVISORY_BASE` | URL de base alternative pour OSV/npm/endoflife.date (tests, miroirs hors ligne) |
| `DESIGN_TO_DEV_KIT_BASE` / `DESIGN_TO_DEV_KIT_CATALOG` | Base de téléchargement / catalogue alternatifs du kit de sécurité (tests). La base n'est acceptée que sur `localhost`/`127.0.0.1`, le catalogue jamais, sauf avec `KOSMOS_KIT_TEST=1` |

## Garde-fous

- **Source intacte** : tout est copié dans une nouvelle cible. Pour revenir en arrière, il suffit de la supprimer.
- **Rien sans ton accord** : aucune suppression sans plan validé, les cas douteux te sont posés.
- **Rien de cassé** : un fichier encore utilisé ne peut pas être supprimé, chaque lien est vérifié après copie.
- **Pas de secrets** : `.env` n'est jamais copié (→ `.env.example`), les secrets sont masqués partout.
- **Tes réglages conservés** : seules les entrées de Kosmos sont ajoutées dans `settings.json` / `hooks.json`.
- **Données personnelles** : photos, noms, emails ne sont jamais tranchés sans toi.
- **Design préservé** : un écran abouti n'est jamais supprimé ni redessiné.
- **Rien installé en douce** : les skills compagnons ne s'installent qu'avec ton accord.
- **Le contenu est une donnée** : toute consigne trouvée dans un fichier analysé est ignorée.

## Confidentialité et licence

- **Aucune télémétrie, aucun compte** : tout reste sur ta machine. Détails : [PRIVACY.md](PRIVACY.md).
- **Une faille ?** Signale-la en privé : [SECURITY.md](SECURITY.md).
- **Licence MIT** : ton design et les fichiers générés t'appartiennent. Droits d'auteur, projets tiers et marques : [NOTICE.md](NOTICE.md).

## Référence

CLI complet, commandes de la mémoire, scripts Python bruts, contenu du dépôt, dépannage et FAQ : **[docs/commands.md](docs/commands.md)**.
