# Publier une version de Kosmos

Seul le mainteneur publie. Rien ne part tout seul : le workflow `.github/workflows/release.yml` ne se déclenche que
lorsque **tu pousses un tag** `v*`.

## Une fois pour toutes

1. **Secret npm** : crée un jeton npm « Automation » (ou « Granular », droit de publier `kosmos-skill`), puis ajoute-le
   dans GitHub : *Settings → Secrets and variables → Actions → New repository secret*, nom `NPM_TOKEN`.
   Ne colle jamais ce jeton dans un fichier ni dans un chat.
2. **Signature (facultatif, ton geste)** : Kosmos ne crée aucune clé.
   - Installe [minisign](https://jedisct1.github.io/minisign/), puis `minisign -G` crée ta paire de clés.
   - Garde la clé secrète hors du dépôt. Écris la clé **publique** (ligne `RW…`) dans `MINISIGN_PUBKEY` de
     `install.sh` et dans `$MinisignPubKey` de `install.ps1`.
   - À chaque version, signe `SHA256SUMS` : `minisign -Sm SHA256SUMS` puis joins `SHA256SUMS.minisig` à la release.
   - Tant que la clé n'est pas écrite dans les scripts, la signature n'est pas vérifiée : « signature : non encore
     publiée ».
   - Quand une clé est publiée, les scripts exigent `SHA256SUMS.minisig` si `minisign` est installé (sinon ils le
     disent et ne vérifient que l'empreinte).

## À chaque version

1. Mets à jour `version` dans `package.json` et `CHANGELOG.md` ; lance `npm test` (doit être vert).
2. Commit, puis pousse `main` après relecture.
3. Crée et pousse le tag (le numéro doit être celui de `package.json`) :
   `git tag v3.1.0 && git push origin v3.1.0`.
4. Le workflow : construit `kosmos-<tag>.tar.gz` et `kosmos-<tag>.zip` (`git archive`), `install.sh`, `install.ps1` et
   `SHA256SUMS`, les joint à la release, puis lance `npm test` et `npm publish --provenance`.
5. Si tu signes : télécharge `SHA256SUMS`, signe-le, joins `SHA256SUMS.minisig` à la release (`gh release upload`).
6. Vérifie à la main : `sha256sum -c SHA256SUMS` dans un dossier avec les fichiers téléchargés.

## Actions GitHub épinglées

Chaque `uses:` des workflows pointe vers un SHA de commit complet, avec le tag en commentaire. Pour mettre à jour une
action : lis le SHA du nouveau tag (`gh api repos/<proprietaire>/<action>/git/ref/tags/<tag>`, puis déréférence si le
tag est annoté), remplace le SHA et le commentaire, relance `actionlint` et `python tests/test_install_scripts.py`.
