#!/usr/bin/env sh
# Kosmos (anciennement design-to-dev) — installation sans npm ni clone, version publiée et vérifiée.
#   sh install.sh                       (dernière version publiée, empreinte SHA-256 vérifiée)
#   sh install.sh --codex               (--claude, --codex, --all ; défaut : les deux)
#   KOSMOS_REF=main sh install.sh       (branche ou tag choisi : NON vérifié, à tes risques)
# Avec Node 18+, délègue à bin/cli.js ; sinon copie la skill directement.
set -eu

REPO="duckysface/kosmos"
NAME="kosmos"
OLD_NAME="design-to-dev"   # ancien nom de la skill
# Clé publique minisign (vide : signature non encore publiée). Voir RELEASING.md.
MINISIGN_PUBKEY=""

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT INT TERM

fail() { echo "Erreur : $*" >&2; exit 1; }

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
  elif command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1" | cut -d' ' -f1
  else fail "ni sha256sum ni shasum : impossible de vérifier l'empreinte."; fi
}

REF="${KOSMOS_REF:-${DESIGN_TO_DEV_REF:-}}"
mkdir "$tmp/x"
if [ -n "$REF" ]; then
  echo "⚠ KOSMOS_REF=$REF : version choisie, NON vérifié (aucune empreinte contrôlée)." >&2
  echo "Téléchargement de $REPO ($REF)…"
  curl -fsSL "https://codeload.github.com/$REPO/tar.gz/$REF" | tar -xz -C "$tmp/x"
else
  api_err=0
  # code HTTP : 200 = réponse, 404 = rien de publié, autre (403 limite, 000 réseau) = API injoignable
  code=$(curl -sSL -o "$tmp/rel.json" -w '%{http_code}' "https://api.github.com/repos/$REPO/releases/latest" 2>/dev/null || echo 000)
  TAG=""
  case "$code" in
    200) TAG=$(sed -n 's/.*"tag_name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$tmp/rel.json" | head -n 1) ;;
    404) ;;
    *) api_err=1 ;;
  esac
  if [ -z "$TAG" ] && [ "$api_err" = 0 ]; then
    code=$(curl -sSL -o "$tmp/tags.json" -w '%{http_code}' "https://api.github.com/repos/$REPO/tags?per_page=1" 2>/dev/null || echo 000)
    case "$code" in
      200) TAG=$(sed -n 's/.*"name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$tmp/tags.json" | head -n 1) ;;
      *) api_err=1 ;;
    esac
  fi
  if [ -z "$TAG" ] && [ "$api_err" = 1 ]; then
    fail "impossible de joindre l'API GitHub (limite ou réseau) : installation refusée. Réessayer plus tard, ou, non vérifié : KOSMOS_REF=main sh install.sh"
  fi
  [ -n "$TAG" ] || fail "aucune version publiée trouvée pour $REPO. Pour installer quand même la branche principale (non vérifié) : KOSMOS_REF=main sh install.sh"
  case "$TAG" in *[!A-Za-z0-9._-]*) fail "nom de version inattendu : $TAG" ;; esac
  REF="$TAG"
  base="https://github.com/$REPO/releases/download/$TAG"
  archive="kosmos-$TAG.tar.gz"
  echo "Téléchargement de $REPO ($TAG)…"
  curl -fsSL "$base/SHA256SUMS" -o "$tmp/SHA256SUMS"     || fail "SHA256SUMS introuvable pour $TAG : installation refusée. (Non vérifié : KOSMOS_REF=$TAG sh install.sh)"
  curl -fsSL "$base/$archive" -o "$tmp/$archive" || fail "archive $archive introuvable pour $TAG."
  if [ -n "$MINISIGN_PUBKEY" ]; then
    if command -v minisign >/dev/null 2>&1; then
      curl -fsSL "$base/SHA256SUMS.minisig" -o "$tmp/SHA256SUMS.minisig" || fail "SHA256SUMS.minisig introuvable : installation refusée."
      minisign -Vm "$tmp/SHA256SUMS" -P "$MINISIGN_PUBKEY" >/dev/null || fail "signature de SHA256SUMS invalide : installation refusée."
      echo "  ✓ signature minisign vérifiée"
    else
      echo "⚠ minisign absent : signature non vérifiée (l'empreinte l'est)." >&2
    fi
  else
    echo "  signature : non encore publiée (l'empreinte SHA-256 est vérifiée)"
  fi
  expected=$(awk -v f="$archive" '$2 == f || $2 == "*" f { print $1 }' "$tmp/SHA256SUMS" | head -n 1)
  [ -n "$expected" ] || fail "$archive absent de SHA256SUMS : installation refusée."
  actual=$(sha256_of "$tmp/$archive")
  [ "$expected" = "$actual" ] || fail "empreinte différente pour $archive (attendue $expected, obtenue $actual) : installation refusée."
  echo "  ✓ empreinte SHA-256 vérifiée"
  tar -xz -C "$tmp/x" -f "$tmp/$archive"
fi
src=$(find "$tmp/x" -mindepth 1 -maxdepth 1 -type d | head -n 1)
[ -n "$src" ] && [ -f "$src/SKILL.md" ] || { echo "Archive inattendue : SKILL.md introuvable." >&2; exit 1; }

if command -v node >/dev/null 2>&1 && node -e 'process.exit(+process.versions.node.split(".")[0] < 18)'; then
  [ $# -gt 0 ] || set -- --all
  # stdin est le script lui-même quand on passe par un pipe : pas de question interactive
  exec node "$src/bin/cli.js" install -y "$@" </dev/null
fi

agents=""
for a in "$@"; do
  case "$a" in
    --claude) agents="$agents claude" ;;
    --codex) agents="$agents codex" ;;
    --all) agents="claude codex" ;;
    *) echo "Option inconnue : $a" >&2; exit 1 ;;
  esac
done
[ -n "$agents" ] || agents="claude codex"

for agent in $agents; do
  case "$agent" in
    claude) dst="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/$NAME" ;;
    codex) dst="$HOME/.agents/skills/$NAME" ;;
  esac
  if [ -e "$dst" ] && ! grep -qx "name: $NAME" "$dst/SKILL.md" 2>/dev/null; then
    echo "$dst existe et ne contient pas $NAME : ignoré." >&2
    continue
  fi
  old="$(dirname "$dst")/$OLD_NAME"
  if [ -f "$old/SKILL.md" ] && grep -qx "name: $OLD_NAME" "$old/SKILL.md" 2>/dev/null; then
    echo "⚠ Ancien dossier $old trouvé (laissé intact) : le retirer seul avec « kosmos uninstall --legacy » si l'ancien nom n'est plus utile (« kosmos uninstall » retirerait aussi la nouvelle)." >&2
  fi
  mkdir -p "$(dirname "$dst")"
  rm -rf "$dst.tmp" && mkdir "$dst.tmp"
  for item in SKILL.md LICENSE README.md scripts references templates; do
    [ -e "$src/$item" ] && cp -R "$src/$item" "$dst.tmp/"
  done
  find "$dst.tmp" -name __pycache__ -type d -prune -exec rm -rf {} +
  echo "$REF" > "$dst.tmp/.version"
  rm -rf "$dst" && mv "$dst.tmp" "$dst"
  echo "  ✓ $agent : $dst"
done

command -v python3 >/dev/null 2>&1 || echo "⚠ Python 3.9+ introuvable : l'installer avant d'utiliser la skill."
echo "Redémarrer l'agent. Claude Code : /kosmos <dossier> — Codex : \$kosmos <dossier>"
