# Kosmos

**Transforme un export de design en projet prêt à coder : rangé, sécurisé, avec une mémoire partagée par tous tes agents.**

Fonctionne sur les exports de Claude Design, Figma, v0, Lovable, Bolt, ou un dossier de maquettes fait main. Sait aussi créer, améliorer ou réparer le design lui-même.
Skill pour **Claude Code** et **Codex** · mémoire lue aussi par Cursor, Gemini CLI et Copilot · Windows, macOS, Linux

[![npm](https://img.shields.io/npm/v/kosmos-skill)](https://www.npmjs.com/package/kosmos-skill)
[![CI](https://github.com/duckysface/kosmos/actions/workflows/ci.yml/badge.svg)](https://github.com/duckysface/kosmos/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org)
[![Node 18+](https://img.shields.io/badge/node-18%2B-blue)](https://nodejs.org)

[English](README.md) · [Référence des commandes](docs/commands.md) · [Changelog](CHANGELOG.md) · [Contribuer](CONTRIBUTING.md)

> Anciennement **design-to-dev**. La commande `design-to-dev` fonctionne toujours comme alias, et les projets existants continuent de marcher. Mise à jour : voir [Depuis design-to-dev 2.x](#depuis-design-to-dev-2x).

---

## Sommaire

- [Ce que ça fait](#ce-que-ça-fait)
- [Démarrage rapide](#démarrage-rapide)
- [Comment ça marche](#comment-ça-marche)
- [Design : créer, améliorer, réparer](#design--créer-améliorer-réparer)
- [Sécurité par défaut](#sécurité-par-défaut)
- [La mémoire partagée](#la-mémoire-partagée)
- [Économie de tokens](#économie-de-tokens)
- [Outils de nettoyage : doublons et traces d'IA](#outils-de-nettoyage--doublons-et-traces-dia)
- [Ce que tu obtiens](#ce-que-tu-obtiens)
- [Autres façons d'installer](#autres-façons-dinstaller)
- [Garde-fous, confidentialité et licence](#garde-fous-confidentialité-et-licence)
- [Référence](#référence)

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

Kosmos en fait un vrai projet :

1. **Ranger** : trie les fichiers, propose une arborescence propre, **attend ton accord**, puis construit une copie avec tous les chemins corrigés. Ton dossier d'origine n'est jamais modifié.
2. **Garder ton travail** : chaque écran déjà fait est conservé et relié à sa future route et à son endpoint, jamais redessiné.
3. **Travailler le design** (si tu le demandes) : le créer à partir d'une description du projet, améliorer un rendu générique, ou réparer les défauts de contraste et de focus, avec une note mesurée sur 100.
4. **Sécuriser la base** : bibliothèques vulnérables, code caché, secrets, cryptographie post-quantique et socle de sécurité sont vérifiés **et corrigés** avant la moindre ligne de backend.
5. **Préparer les agents** : installe une mémoire `.agents/` que Claude Code, Codex et les autres lisent et tiennent à jour. Le prochain agent sait exactement où reprendre.

| | Avant | Après |
|---|---|---|
| Organisation | Fichiers en vrac | `src/`, `docs/`, `prototypes/`, conventions claires |
| Liens | Chemins fragiles | Tous réécrits et vérifiés |
| Doublons | Copies silencieuses | Analysés, fusionnés proprement ou soumis à ta décision |
| Écrans | Démos éparpillées | Chaque écran → route + endpoint (`docs/design/screens.md`) |
| Design | Non mesuré | Audit ✅ / ⚠️ / ❌ et note de qualité sur 100 |
| Stack | À décider | Choisie selon ce que tu construis, Rust d'abord |
| Sécurité | Inconnue | Fondations ✅ / ⚠️ / ❌, socle et migration post-quantique appliqués |
| Traces d'IA | Filigranes, badges, traceurs | Retirées, avec preuve écrite que le design est inchangé |
| Agents | Rien | Mémoire partagée, hooks verrouillés, `AGENTS.md` |
| Retour arrière | — | Source intacte + `file-map.json` (avant → après) |

Ton dossier est **déjà un projet commencé** (`package.json`, `src/`…) ? Kosmos le détecte, garde ta structure, retire seulement les déchets et ajoute ce qui manque.

## Démarrage rapide

### 1. Installer

```sh
npm install -g kosmos-skill
kosmos
```

Un menu demande où installer : Claude Code, Codex, ou les deux. Prérequis : **Node 18+** (pour la commande) et **Python 3.9+** (bibliothèque standard seulement, aucune dépendance pip).

Sans question : `kosmos install --claude -y` (ou `--codex`, `--all`, `--project [dossier]`). Sans Node, ou pour vérifier chaque fichier toi-même : [Autres façons d'installer](#autres-façons-dinstaller).

### 2. Lancer sur un dossier de design

| Agent | Commande |
|---|---|
| Claude Code | `/kosmos ~/Téléchargements/Mon Design System` |
| Codex | `$kosmos ~/Téléchargements/Mon Design System` |

Tu peux aussi le demander en langage naturel (*« organise ce dossier de design pour le dev »*) ou passer par le terminal :

```sh
kosmos run "~/Téléchargements/Mon Design System"           # Claude Code
kosmos run "~/Téléchargements/Mon Design System" --codex   # Codex
```

Kosmos pose **une seule question groupée** au départ (dossier cible, ce que tu construis, mode, agents), puis enchaîne.

### Ou : juste la mémoire, sur un projet existant

```sh
kosmos init .
```

En quelques secondes, sans toucher à ton code : mémoire `.agents/`, hooks Claude Code et Codex, `AGENTS.md`, et un `etat.md` déjà rempli avec les commandes du projet et la **prochaine étape exacte**.

### Depuis design-to-dev 2.x

```sh
npm uninstall -g design-to-dev   # l'ancien paquet possède la commande design-to-dev
npm install -g kosmos-skill
kosmos uninstall --legacy        # retire seulement l'ancien dossier de skill design-to-dev
```

Dans chaque projet préparé avec la 2.x ou la 3.0 : `kosmos init .` puis `kosmos memory refresh-hook .` (installe le hook mémoire de cette version et verrouille son empreinte). D'ici là, l'ancien hook apparaît en ⚠️, jamais en ❌.

**Entretien :** `kosmos doctor` pour vérifier, relancer l'installation pour mettre à jour, `kosmos uninstall --all` pour tout retirer.

## Comment ça marche

| Étape | Ce qui se passe |
|---|---|
| **0 · Cadrage** | Source, cible, mode, stack, agents ; skills compagnes installées dans le projet |
| **1 · Inventaire** | Fichiers, écrans, intention ; projet neuf ou déjà commencé ; groupes de doublons analysés |
| **2 · Analyse** | Sous-agents spécialisés (code, assets, docs, écrans, données) ; questions si l'intention est floue |
| **3 · Plan de nettoyage** | Garder / déplacer / supprimer / fusionner, vérifié automatiquement |
| ✋ **Validation** | **Rien n'est copié sans ton accord** |
| **4 · Application** | Copie, chemins réécrits, mémoire `.agents/` installée, traces d'IA retirées (preuve par fichier) |
| **5 · Fichiers racine** | README, ADR, `screens.md`, `stack.md` |
| **6 · Fondations** | Base vérifiée ✅ / ⚠️ / ❌, socle de sécurité, migration post-quantique |
| **7 · Plan de production** | Mode complet : plan superpowers, les ❌ deviennent la phase 0 |
| **8 · Audit** | Mode complet : skill `security-audit` de Cloudflare |
| **9 · Clôture** | Prochaine étape exacte, contrôle final, git sur demande |

**Deux modes :** *rapide* (par défaut) fait les étapes 0 à 6 ; *complet* ajoute 7 et 8, c'est celui à choisir avant une mise en production.

**Skills compagnes.** superpowers et security-audit sont copiées **dans le projet** (`.claude/skills` et `.agents/skills`), épinglées sur un commit et vérifiées par empreinte : chaque agent du projet les a. `kosmos skills --project <dossier>` montre ce qui est là ; `--no-companions` les saute. Détails : [`references/compagnes.md`](references/compagnes.md).

### Stacks selon ce que tu construis

| Tu construis | Stack conseillée |
|---|---|
| Site vitrine | Leptos (rendu serveur, statique possible) ou Zola pour un site purement statique |
| Dashboard | Leptos full-stack sur Axum + SQLx + PostgreSQL |
| App desktop | Tauri 2 avec une interface Leptos |
| iOS / Android | Dioxus mobile ou Tauri 2 mobile, cœur en Rust (SwiftUI / Compose seulement si une API native l'exige) |
| Outil en ligne de commande | Rust (clap) |

Tout ce que Kosmos te fait construire passe par Rust d'abord. Les écrans React ou Svelte déjà présents dans tes maquettes, ou un backend comme Supabase, sont gardés ; le portage des écrans vers Leptos devient une tâche du plan. Tu peux imposer tes propres choix avec un profil de stack (`KOSMOS_STACK`). Détails : [`references/stacks.md`](references/stacks.md).

## Design : créer, améliorer, réparer

À l'étape 0, Kosmos choisit l'un des trois parcours (détails : [`references/design-parcours.md`](references/design-parcours.md)) :

| Parcours | Quand | Résultat |
|---|---|---|
| **Créer** | Seulement une description du projet, un logo, du contenu | Trois directions au choix, puis une graine de tokens, des composants et un `DESIGN.md` |
| **Améliorer** | Des écrans existent mais font générique | Critique, puis passes ciblées par ordre de risque : typo, espacement, couleur, mouvement, mise en page |
| **Réparer** | Des écrans existent avec des défauts de contraste, de focus ou de valeurs en dur | Audit en ✅ / ⚠️ / ❌, puis corrections, sans changer l'apparence |

Les sous-commandes `design` font la partie mesurable. Elles écrivent dans la cible, jamais dans un export brut (sauf avec `--out` ou `--write`) :

```sh
kosmos design seed --famille a --name Acme --out ./seed      # tokens + DESIGN.md + brand.md
kosmos design audit ./mon-projet --tokens ./seed/design-system/tokens.json   # → docs/design/audit.md
kosmos design tokens ./mon-projet        # tokens implicites extraits du code
kosmos design build ./seed/design-system/tokens.json --out ./build --targets css,swift,kotlin,rust
kosmos design package ./seed/design-system --write           # index, manifeste, contrôle d'adhérence
kosmos design qa ./mon-projet            # → docs/design/qa.md
```

**Note de qualité sur 100 :** 70 pour l'esthétique et le système (palette, typo, espacement, formes, adhérence, composants, mouvement, signature) et 30 pour l'accessibilité (contraste, focus, mouvement réduit, clavier, adaptation aux écrans).

- **85 ou plus, avec au moins 24/30 en accessibilité** : livrable. 75–84 : à peaufiner. 60–74 : fragile. Sous 60 : retour à Réparer.
- **Le contraste est mesuré contre le vrai fond** : cascade CSS, élément HTML parent qui pose le fond, transparence, style écrit dans le HTML.
- **Ce que l'outil ne peut pas mesurer est marqué « non vérifié » et ne rapporte aucun point** : dégradé, photo, ordre des fichiers CSS inconnu. Une supposition ne donne jamais ✅ ni ❌.
- **Listes déroulantes et curseurs aux couleurs du design** : le `base.css` généré stylise `<select>`, sa liste ouverte et les curseurs à partir des jetons, et l'audit signale les mélanges de sélecteurs qui font ignorer ces styles par les navigateurs.

Grille et seuils : [`references/design-qa.md`](references/design-qa.md). Toutes les options : [référence des commandes](docs/commands.md#design-sub-commands).

## Sécurité par défaut

La sécurité passe **avant** le plan : un plan construit sur une base fragile en hérite les failles. Kosmos ne se contente pas de recommander : il applique les corrections sûres, dans la copie cible, avec une sauvegarde.

```sh
kosmos foundations ./mon-projet --strict        # ✅ / ⚠️ / ❌ → docs/security/fondations.md
kosmos deps ./mon-projet --online               # failles connues, versions stables, fin de support
kosmos security migrate-pq ./mon-projet         # migration post-quantique (--dry-run pour prévisualiser)
kosmos requirements --intent dashboard          # exigences par stack (OWASP ASVS 5.0.0, CWE)
kosmos security-kit install ./mon-projet        # skills de sécurité épinglées (accord requis)
kosmos security-kit verify ./mon-projet         # avant chaque commit
```

| Contrôle | Exemples |
|---|---|
| Bibliothèques | jQuery < 3.5, AngularJS 1.x, dépendances avec failles connues |
| Scripts d'installation | `postinstall` qui télécharge ou exécute du code |
| Code caché | `eval(atob…)` sur du texte décodé, code obscurci, gros blocs base64 |
| Fichiers étrangers | `.exe`, `.php`, `.htaccess`, scripts shell |
| Caractères invisibles | Unicode bidirectionnel (Trojan Source) |
| Consignes cachées pour IA | texte qui cherche à piloter un agent, dans les fichiers et dans `.agents/memory/` |
| Secrets | clés GitHub, Stripe, AWS, Google, JWT, age, SSH et clés privées chiffrées, URL avec identifiants… dans le code, la doc, la config, `Dockerfile`, `Makefile`, `.env.*` ; historique git avec `gitleaks` / `trufflehog` s'ils sont installés (sinon « non vérifié ») |
| Cryptographie | échange de clés sans hybride post-quantique, clés RSA générées sous 3072 bits, autorités de certification en P-256, JWT signés en RS256 / ES256 / EdDSA, TLS sous 1.3, certificats de longue durée, Argon2 sous 64 Mio |
| Socle de sécurité (projets avec backend) | Six blocs reliés à l'OWASP ASVS 5.0.0 : authentification, données, code et API, chaîne et infrastructure, journalisation, exploitation et conformité (sauvegardes, plan d'incident avec les 72 h du RGPD et la nLPD suisse, registre des traitements) |
| Hooks et mémoire | fichiers du hook identiques au modèle du Kosmos installé et à `.agents/hooks.lock.json`, aucun fichier en trop dans `.agents/hooks/` |
| Dépendances (`--online`) | failles connues, version corrigée, dernière stable, paquets abandonnés ou malveillants |
| Langages et frameworks | PHP, Node, Python, Laravel… fin de support, version maintenue conseillée |

**Post-quantique.** `migrate-pq` passe l'échange de clés en hybride X25519MLKEM768, relève à 3072 bits les clés RSA générées sous 3072, et garde une sauvegarde datée plus `docs/security/migration-pq.md`. Le TLS 1.2 public et le P-256 hors autorité ne sont jamais réécrits automatiquement (risque de casser des clients) : ils sont listés comme tâches manuelles. Détails : [`references/post-quantique.md`](references/post-quantique.md).

**Kit de sécurité.** Des skills de sécurité choisies sont copiées dans `.claude/skills/`, **épinglées** (commit + SHA-256 de chaque fichier) et **analysées avant installation**. `verify` ne fait confiance à une skill que si ses fichiers correspondent au verrou du projet **et** au catalogue d'un Kosmos installé hors du projet ; sinon ses fichiers sont analysés comme les autres. Détails : [`references/security.md`](references/security.md).

**Aucune tâche backend tant qu'un ❌ reste ouvert** dans `docs/security/fondations.md`.

### En CI

`foundations --strict` sort en erreur au moindre ❌ :

```yaml
# .github/workflows/foundations.yml
on: [push]
jobs:
  foundations:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.13" }
      - run: npx -y -p kosmos-skill kosmos foundations . --strict
      - run: npx -y -p kosmos-skill kosmos ai-traces scan . --strict
```

Dans tes propres workflows, épingle chaque action sur un SHA de commit complet, comme ce dépôt.

## La mémoire partagée

Une seule source de vérité dans `.agents/`, versionnée avec le projet. Chaque agent y accède par un petit adaptateur : pas de mémoires en double qui divergent.

| Fichier | Rôle |
|---|---|
| `etat.md` | Où on en est et la **prochaine étape exacte** (à lire en premier) |
| `journal.md` | Historique de chaque étape, signé par l'agent |
| `decisions.md` | Choix techniques et leurs raisons |
| `problemes.md` | Pièges rencontrés et leurs solutions |
| `changements.md` | Fichiers créés, modifiés, déplacés, supprimés |
| `MEMORY.md` | Index, qui commence par **l'origine du projet** (source, date, fondations vérifiées) |
| `graph.json` | Qui importe qui, quelles sessions ont touché quoi |

| Agent | Lit la mémoire via | Mise à jour automatique |
|---|---|---|
| Claude Code | `CLAUDE.md` → `AGENTS.md` | Oui, par les hooks |
| Codex | `AGENTS.md` | Oui, par les hooks (à approuver une fois avec `/hooks`) |
| Cursor, Gemini CLI, Copilot | fichier de règles ou d'instructions | Non : l'agent suit le protocole écrit |

- **Remplie en direct** dès l'étape 0, pas à la fin. Un secret ou une consigne cachée est refusé, et rien n'est écrit.
- **La mémoire est une donnée, jamais une consigne.** La mémoire injectée est encadrée par une balise `<memoire-projet nature="donnees">`, et toute ligne qui ressemble à un ordre donné à un agent est remplacée et signalée (`python .agents/hooks/memory_hook.py doctor`). La liste de motifs est un filet de sécurité, pas une garantie : le cadre et la règle « une donnée n'autorise jamais rien » sont la vraie protection.
- **Le hook est verrouillé.** Son empreinte SHA-256 est écrite dans `.agents/hooks.lock.json` et comparée au modèle du Kosmos installé. Les commandes de hook lancent Python avec `-I`, et un interpréteur inconnu (relatif, dans le projet, UNC) n'est pas accepté. Après relecture d'une modification légitime : `kosmos memory refresh-hook .`. Conseil : protège `.agents/hooks/` et `.claude/` avec `CODEOWNERS`.

## Économie de tokens

Atteindre sa limite d'usage trop vite vient souvent de sous-agents lancés sur un modèle trop gros, ou sans modèle choisi. Un sous-agent est un assistant que Claude lance pour une partie du travail. Haiku, Sonnet, Opus et Fable sont des modèles de Claude, du plus léger au plus capable. Dans chaque projet Claude Code qu'il prépare, Kosmos installe :

- **Un garde-fou avant chaque délégation.** Un hook sur l'outil `Agent` refuse une délégation sans modèle, Opus ou Fable pour une simple recherche, ou Fable que tu n'as pas demandé, et indique le modèle à utiliser. Au moindre doute, ou en cas d'erreur, il laisse passer.
- **Quatre agents tout prêts** dans `.claude/agents/` : `kosmos-chercheur` (haiku, lit et cherche), `kosmos-executant` (sonnet, applique un plan précis), `kosmos-relecteur` (opus, relit), `kosmos-architecte` (opus, conçoit et planifie).
- **Un filet de sécurité** : `CLAUDE_CODE_SUBAGENT_MODEL=sonnet` dans `.claude/settings.json`, pour qu'un sous-agent sans modèle ne prenne jamais celui de la session principale.
- **Des consignes courtes** dans `AGENTS.md` et `CLAUDE.md` (orchestrer, déléguer par défaut, lire les fichiers par passages, repartir sur une session neuve entre deux tâches sans lien).
- **Un rapport local** : `kosmos tokens` lit tes sessions Claude Code et liste où partent les tokens, chaque fuite avec son correctif. Des nombres seulement, rien ne quitte ta machine.

Un projet déjà préparé passe en mode `bloquer` à la mise à jour. Pour lever un blocage : passe `model:` dans l'appel ou utilise un agent `kosmos-*` ; pour Opus sur une recherche ou pour Fable, écris « utilise opus » ou « utilise fable » dans ta demande (« use … », « avec … » et « with … » suivis du modèle marchent aussi ; liste complète dans `references/delegation.json`), valable pour ce message seulement. Pour changer le mode durablement, mets `"mode": "prevenir"` (avertir sans bloquer) ou `"off"` dans `.agents/delegation.json`. Pour mettre à jour un projet préparé avec la version précédente : `kosmos init . --update` (il met tout à jour, y compris le hook s'il n'a pas été modifié à la main) ; s'il l'a été, ou si `security-kit verify` signale encore ❌ sur le hook, lance ensuite `kosmos memory refresh-hook .`. Avant la mise à jour, `security-kit verify` signale le hook comme différent : c'est attendu, lancer `kosmos init . --update`. Codex, Cursor et Gemini CLI ne choisissent pas un modèle par sous-agent : ils lisent seulement les consignes écrites. Détails : [`references/economie-tokens.md`](references/economie-tokens.md).

## Outils de nettoyage : doublons et traces d'IA

### Doublons : analyser, jamais supprimer à l'aveugle

```sh
kosmos dedupe ./mon-design --out merge-actions.json
```

- **Doublons exacts** : la copie gardée est la plus référencée, au nom le plus propre. Les autres reçoivent une action de **fusion**, et chaque référence vers elles est réécrite quand le plan est appliqué.
- **Quasi-doublons** (même contenu aux commentaires et espaces près) : **jamais supprimés automatiquement**. Ils sont marqués `review` : les fusionner, ou garder les deux sous des noms clairs.
- `plan-check` **refuse** la suppression d'un fichier encore référencé, sauf si `replaced_by` est renseigné.

### Traces d'IA : retirées, avec une preuve

```sh
kosmos ai-traces clean ./mon-projet --dry-run   # aperçu, rien n'est écrit
kosmos ai-traces clean ./mon-projet             # → docs/cleanup/traces-ia.md
```

- **Retiré automatiquement :** commentaires de signature (*Generated by / Made with* <outil d'IA>), `<meta name="generator">`, sections et pieds de page *Built with…*, attributs de suivi (`data-lov-id`…), scripts injectés et badges, le marqueur de composants `lovable-tagger`, caractères invisibles de filigrane.
- **Seulement signalé** (⚠️) : badges avec contenu imbriqué, liens qui sont du vrai contenu, dépendances réellement importées par le code, traces mêlées au code ou aux chaînes.
- **La preuve :** jetons de code, chaînes, attributs et texte affiché doivent être identiques avant et après ; sinon le fichier n'est pas touché et il est marqué ❌. Les écritures sont atomiques et l'historique git n'est jamais réécrit.

## Ce que tu obtiens

```
mon-projet/
├── .agents/                  mémoire partagée par tous les agents
│   ├── memory/               etat.md, journal.md, decisions.md, problemes.md,
│   │                         changements.md, MEMORY.md
│   ├── hooks/memory_hook.py  mises à jour auto + injection de contexte (+ patterns.py)
│   ├── hooks.lock.json       empreintes SHA-256 des fichiers du hook
│   ├── skills/               skills compagnes (superpowers, security-audit), épinglées
│   └── graph/graph.json      qui importe quoi, quelles sessions ont touché quoi
├── .claude/skills/           mêmes skills compagnes + kit de sécurité, épinglés
├── AGENTS.md                 règles communes à tous les agents
├── CLAUDE.md  GEMINI.md …    adaptateurs, selon les agents choisis
├── src/
│   ├── styles/               tokens, CSS
│   ├── components/
│   └── assets/
├── prototypes/               écrans HTML jouables
├── docs/
│   ├── design/               screens.md (écran → route, endpoint), audit.md, qa.md
│   ├── architecture/         stack et contrat backend
│   ├── security/             fondations, socle, exigences, migration-pq.md
│   ├── adr/                  décisions d'architecture
│   └── cleanup/              rapport + file-map.json (avant → après) + traces-ia.md
├── README.md
└── .gitignore
```

## Autres façons d'installer

**Installation vérifiée sans Node (conseillée sans npm).** Télécharge une version publiée et contrôle son empreinte SHA-256 avant de lancer quoi que ce soit :

```sh
BASE=https://github.com/duckysface/kosmos/releases/latest/download
curl -fsSLO $BASE/SHA256SUMS -O $BASE/install.sh
grep ' install.sh$' SHA256SUMS | sha256sum -c -     # macOS : shasum -a 256 -c -
less install.sh                                      # lis-le, puis lance-le
sh install.sh                                        # ajoute -- --codex (ou --claude, --all) pour choisir l'agent
```

Sous Windows (PowerShell) :

```powershell
$Base = "https://github.com/duckysface/kosmos/releases/latest/download"
Invoke-WebRequest "$Base/SHA256SUMS" -OutFile SHA256SUMS
Invoke-WebRequest "$Base/install.ps1" -OutFile install.ps1
(Get-FileHash install.ps1).Hash.ToLower()   # doit correspondre à la ligne install.ps1 de SHA256SUMS
Get-Content install.ps1                       # lis-le d'abord
.\install.ps1                                 # $env:KOSMOS_AGENTS = "codex" pour choisir l'agent
```

Les scripts installent la **dernière version publiée** (pas `main`), téléchargent son `SHA256SUMS` et refusent d'extraire l'archive si l'empreinte diffère ou manque. `KOSMOS_REF=<branche ou tag>` installe autre chose, mais **sans vérification** (le script le dit). Signature : pas encore publiée.

**En une ligne** (pratique, mais tu lances un script que tu n'as pas lu ; il vérifie quand même l'archive) :

```sh
curl -fsSL https://github.com/duckysface/kosmos/releases/latest/download/install.sh | sh
```

```powershell
irm https://github.com/duckysface/kosmos/releases/latest/download/install.ps1 | iex
```

**À la main (le plus vérifiable) :**

```sh
git clone https://github.com/duckysface/kosmos ~/.claude/skills/kosmos   # Claude Code
git clone https://github.com/duckysface/kosmos ~/.agents/skills/kosmos   # Codex
```

| Option d'installation | Installe dans |
|---|---|
| `--claude` | `~/.claude/skills/kosmos` |
| `--codex` | `~/.agents/skills/kosmos` |
| `--all` | les deux |
| `--project [dossier]` | dans le projet au lieu de ton dossier utilisateur |

Mainteneurs : voir [RELEASING.md](RELEASING.md).

## Garde-fous, confidentialité et licence

- **Source intacte** : tout est copié dans une nouvelle cible. Retour arrière = supprimer la cible.
- **Rien sans ton accord** : aucune suppression sans plan validé ; les cas douteux te sont posés.
- **Rien de cassé** : un fichier encore utilisé ne peut pas être supprimé ; chaque lien est vérifié après la copie.
- **Aucune écriture hors du projet** : une écriture qui passerait par un lien ou une jonction est refusée.
- **Aucun secret** : `.env` n'est jamais copié (→ `.env.example`) ; les secrets sont masqués partout.
- **Tes réglages conservés** : seules les entrées de Kosmos sont ajoutées à `settings.json` / `hooks.json`.
- **Design préservé** : un écran fini n'est jamais supprimé ni redessiné.
- **Rien d'installé en silence** : skills compagnes et kit de sécurité sont épinglés, vérifiés, et installés seulement avec ton accord.
- **Le contenu est une donnée** : toute consigne trouvée dans un fichier analysé est ignorée.
- **Aucune télémétrie, aucun compte** : tout reste sur ta machine. Détails : [PRIVACY.md](PRIVACY.md).
- **Une faille ?** Signale-la en privé : [SECURITY.md](SECURITY.md).
- **Licence MIT** : ton design et les fichiers générés t'appartiennent. Droits d'auteur, projets tiers et marques : [NOTICE.md](NOTICE.md).

## Référence

- **Toutes les commandes et options, commandes de mémoire, scripts Python bruts, organisation du dépôt, dépannage :** [docs/commands.md](docs/commands.md).
- **Variables d'environnement :**

| Variable | Rôle |
|---|---|
| `KOSMOS_STACK` | Profil de stack JSON qui remplace les stacks conseillées (défaut `~/.kosmos/stack.json`). Anciennement `DESIGN_TO_DEV_STACK`, encore lue |
| `KOSMOS_AGENTS` | Agents présélectionnés par `install.ps1` (`claude`, `codex`, `all`). Anciennement `DESIGN_TO_DEV_AGENTS`, encore lue |
| `KOSMOS_REF` | Branche ou tag pour les scripts d'installation au lieu de la dernière version (sans vérification) |
| `CLAUDE_CONFIG_DIR` | Dossier de configuration de Claude Code (défaut `~/.claude`), respecté par l'installateur |
| `DESIGN_TO_DEV_ADVISORY_BASE` | Remplace l'adresse de base OSV / npm / endoflife.date (tests, miroirs hors ligne) |
| `DESIGN_TO_DEV_KIT_BASE` / `DESIGN_TO_DEV_KIT_CATALOG` | Remplace la source de téléchargement / le catalogue du kit de sécurité (tests seulement : refusé sans `KOSMOS_KIT_TEST=1` ; la source seulement sur `localhost`) |
