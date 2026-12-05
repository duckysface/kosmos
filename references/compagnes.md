# Skills compagnes : superpowers et security-audit

Kosmos s'appuie sur deux skills d'autres auteurs :
- **superpowers** (Jesse Vincent, MIT, https://github.com/obra/superpowers) : idée → conception → plan → exécution
  par sous-agents → revue (`brainstorming`, `writing-plans`, `subagent-driven-development`,
  `verification-before-completion`…) ;
- **security-audit** (Cloudflare, MIT, https://github.com/cloudflare/security-audit-skill) : méthode d'audit de sécurité.

Deux façons de les avoir : Kosmos les copie **dans le projet** (par défaut), ou l'utilisateur les installe **pour tout
son poste**, outil par outil. Les deux peuvent coexister : une compagne déjà trouvée n'est jamais recopiée.

## 1. Installation par Kosmos dans le projet (par défaut)

À l'étape 0, dès que la cible est connue :

```bash
python "$SKILL/scripts/detect_project.py" skills --project "<cible>" --install "<cible>"
# ou : kosmos skills --project "<cible>" --install "<cible>"
```

- Kosmos cherche chaque compagne dans les dossiers de l'utilisateur (`~/.claude/skills` ou `CLAUDE_CONFIG_DIR`,
  `~/.agents/skills`, `~/.codex/skills`, extensions Gemini, extensions Claude Code et Codex) **et** dans le projet
  (`<cible>/.claude/skills`, `<cible>/.agents/skills`).
- Une compagne absente partout est copiée **sans question** dans `<cible>/.claude/skills/<nom>` (Claude Code) et
  `<cible>/.agents/skills/<nom>` (Codex, Gemini, Cursor, Copilot et les autres agents qui lisent ce dossier). Seules les
  skills manquantes sont copiées.
- La copie passe par le kit (`security_kit.py`) : archive du commit épinglé dans `references/security-kit.json`,
  empreinte SHA-256 de **chaque** fichier, scan (consignes cachées, caractères invisibles, commandes exécutées au
  chargement, contournement des permissions, hooks, binaires). Rien de ce qui est téléchargé n'est exécuté.
- Elle écrit `.claude/security-kit.lock.json` (empreintes et copies), `.claude/skills/THIRD_PARTY_NOTICES.md` et
  `.agents/skills/THIRD_PARTY_NOTICES.md` (licences, auteurs). `kosmos security-kit verify <cible>` contrôle ensuite
  les deux copies : un fichier modifié dans l'une ou l'autre donne ❌.
- Noter le résultat dans le journal et dans `etat.md` (une ligne : compagnes copiées, refusées ou déjà présentes).

**Refus et repli.** Sans réseau, si une empreinte ne correspond pas, ou si le scan donne un ❌ : la skill est refusée,
rien n'est écrit pour elle (jamais de copie partielle ni non vérifiée), la raison est affichée et le repli décrit à
chaque étape s'applique (plan écrit à la main, relecture des exigences). Noter la raison dans le journal.

**Ne rien écraser.** Un dossier du même nom qui n'a pas été posé par le kit (skill du projet) est conservé ; la skill
est alors marquée « ignorée ». Une copie du kit modifiée à la main est aussi conservée (`verify` la signale).

**Jamais d'installation globale par Kosmos** : rien n'est écrit dans `~/.claude` ni dans `~/.agents`.

**Sans installation** : `--no-companions` (ou un refus explicite de l'utilisateur) n'installe rien et affiche
seulement les commandes ci-dessous ; c'est l'ancien comportement. Ce refus tient pour la suite : `security-kit install`
(étape 6b) ne choisit jamais une compagne d'office, seulement si on la nomme (`--only`).

**Cible créée à l'étape 0.** Une cible qui ne contient que ces copies compte comme vide pour `organize.py apply` à
l'étape 4 : seulement `.claude/skills` et `.agents/skills`, des noms valides, et chaque fichier listé dans le verrou avec
la bonne empreinte. Tout autre fichier (ou un verrou qui désigne un autre dossier) la rend non vide, comme avant.

**Scripts inclus.** superpowers contient des scripts (`subagent-driven-development/scripts/sdd-workspace`,
`brainstorming/scripts/server.cjs`…). Ils passent par le même scan et ne sont jamais lancés par Kosmos ; un agent ne
les lance qu'avec l'accord de l'utilisateur, comme les autres scripts des skills du kit.

**Statistiques de superpowers : coupées dans le projet.** Le compagnon visuel de `brainstorming` (optionnel, lancé
seulement si l'utilisateur l'accepte) charge son logo depuis le site de l'auteur, avec le numéro de version (section
« Visual companion telemetry » du README ; variable lue par `brainstorming/scripts/server.cjs`, lignes 107-112). Kosmos
ne le lance qu'avec `SUPERPOWERS_DISABLE_TELEMETRY=1` dans l'environnement de cette commande : la règle est écrite dans
la section « Kit de sécurité » de `AGENTS.md` (étape 6b) et rappelée dans la sortie de `skills --install`. Jamais dans
les réglages globaux ni dans `.claude/settings.json`.

**Mise à jour du catalogue** (mainteneurs de Kosmos) : choisir un commit, récupérer son archive dans un dossier vide,
sans rien exécuter, relire les fichiers, recalculer les empreintes avec le code du kit, vérifier la licence ; noter le
commit, sa date et le résultat de la relecture dans `references/security-kit.json` (`sha`, `date`, `note`, `checked`).

## 2. Installation globale par l'utilisateur, outil par outil

C'est **un geste de l'utilisateur, pas de Kosmos** : Kosmos peut afficher ces commandes, jamais les lancer.

### superpowers

Commandes reprises telles quelles du README de superpowers (https://github.com/obra/superpowers, section
« Installation », commit `22f0b463e7a5` du 2026-11-03). Avec plusieurs outils, installer superpowers dans chacun.

| Outil | Commande |
|---|---|
| Claude Code (marketplace officiel) | `/plugin install superpowers@claude-plugins-official` |
| Claude Code (marketplace superpowers) | `/plugin marketplace add obra/superpowers-marketplace` puis `/plugin install superpowers@superpowers-marketplace` |
| Codex (app) | Plugins dans la barre latérale → Superpowers (section Coding) → `+` |
| Codex CLI | `/plugins`, chercher `superpowers`, puis `Install Plugin` |
| Cursor | `/add-plugin superpowers` dans le chat Cursor Agent (ou chercher « superpowers » dans le marketplace) |
| Gemini CLI | `gemini extensions install https://github.com/obra/superpowers` (mise à jour : `gemini extensions update superpowers`) |
| GitHub Copilot CLI | `copilot plugin marketplace add obra/superpowers-marketplace` puis `copilot plugin install superpowers@superpowers-marketplace` |
| Kimi Code | `/plugins` → Marketplace → Superpowers, ou `/plugins install https://github.com/obra/superpowers` |
| OpenCode | installation propre à OpenCode, décrite dans https://raw.githubusercontent.com/obra/superpowers/22f0b463e7a5e579904dd6211a520321035526f7/.opencode/INSTALL.md (le README propose de la faire suivre par l'agent : la lire soi-même d'abord) |
| Qwen Code | `qwen extensions install obra/superpowers` (choisir `superpowers`) ; mise à jour : `qwen extensions update superpowers` |
| Devin CLI | `devin plugins install obra/superpowers` ; mise à jour : `devin plugins update superpowers` |
| Factory Droid | `droid plugin marketplace add https://github.com/obra/superpowers` puis `droid plugin install superpowers@superpowers` |
| Grok Build CLI | `grok plugin install superpowers@xai-official --trust` (ou `/marketplace` dans l'interface) |
| Pi | `pi install git:github.com/obra/superpowers` |
| Hermes Agent | `hermes plugins install obra/superpowers --enable` (relancer les sessions ouvertes) |
| Muse | `git clone https://github.com/obra/superpowers.git`, `muse plugins install ./superpowers`, `muse plugins approve superpowers` ; mise à jour : `muse plugins update superpowers` |
| Antigravity | `agy plugin install https://github.com/obra/superpowers` |

Ces installations globales ajoutent souvent un hook de démarrage (injection de `using-superpowers`) : c'est la
différence avec la copie dans le projet, qui n'installe aucun hook.

### security-audit

D'après le README de https://github.com/cloudflare/security-audit-skill (section « Installation », commit
`c1c8a8c14710`, celui épinglé par le kit) :

```bash
npx skills add https://github.com/cloudflare/security-audit-skill --skill security-audit           # dans le projet
npx skills add https://github.com/cloudflare/security-audit-skill --skill security-audit --global  # pour tout le poste
```
