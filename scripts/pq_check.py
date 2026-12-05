"""Kosmos : cryptographie post-quantique — détection (règles `pq-*`, `crypto-*`, `argon2-low-memory`) et migration
appliquée par défaut (`security_check.py migrate-pq`). Stdlib uniquement ; appelé par `security_check.py`.

La migration réécrit, ligne par ligne, les motifs reconnus sans ambiguïté dans le projet cible, après avoir
sauvegardé chaque fichier dans `docs/security/migration-pq/sauvegarde/`. Une ligne ambiguë n'est jamais
réécrite : elle part dans la liste d'exécution de `docs/security/migration-pq.md`, que l'agent exécute à
l'étape 6 (implémenter, tester, cocher avec la preuve). La source d'un export de design brut n'est jamais
modifiée. Kosmos n'ajoute ni ne télécharge aucune dépendance : celles qu'exige la migration sont ajoutées
au projet par l'agent, après contrôle de version et de failles.
"""
import datetime
import json
import re
import time
from pathlib import Path

JS = {".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx"}
SHELL = {".sh", ".bash", ".zsh", ".ps1", ".bat", ".cmd"}
EXTRA_EXT = {".go", ".conf", ".cs"} | SHELL      # ajoutés aux extensions scannées par security_check.py
BACKUP_DIR = "docs/security/migration-pq/sauvegarde"
REPORT = "docs/security/migration-pq.md"
SKIP_REL = ("docs/security/migration-pq/",)  # sauvegardes : jamais scannées ni réécrites
MAX_READ = 1024 * 1024
BOM = chr(0xFEFF)
COMPAT_MARK = "compat-tls12=oui"
MIGRATE_CMD = "kosmos security migrate-pq <cible>"
MIGRATE_HINT = (f"Migration : `{MIGRATE_CMD}` (écrit par défaut, avec sauvegarde ; `--dry-run` pour l'aperçu ; "
                "`--compat-tls12` pour garder TLS 1.2)")
HYBRID = "X25519MLKEM768"
HYBRID_LIST = HYBRID + ":X25519"
ROTATION_NOTE = "CA à durée courte : rotation décrite dans docs/security/migration-pq.md (pki-courte)"

CHROME_POST = "https://blog.google/security/keeping-https-connections-safe-in-chrome/"
# id → (titre, CWE, ASVS, correctif en français). Identifiants ASVS 5.0.0 ; l'ancien noté ainsi : (4.0.3 : V9.1.2)
# (table officielle de correspondance du dépôt OWASP/ASVS, tag v5.0.0, dossier `5.0/mappings`).
RULE_INFO = {
    "pq-tls-classic": (
        "TLS sans échange de clés hybride post-quantique", "CWE-327", "V12.1.2 (4.0.3 : V9.1.2)",
        f"Échange hybride {HYBRID} : rustls 0.23 + fournisseur `aws-lc-rs` (feature `prefer-post-quantum`) ; "
        f"OpenSSL ≥ 3.5 / nginx `ssl_ecdh_curve {HYBRID_LIST}` ; Go et Node : {HYBRID} en tête. "
        "Liens internes : n'autoriser que ce groupe. RSA aussi : plus d'échange de clés RSA (il disparaît avec "
        "TLS 1.3 seul) et clé de certificat RSA de 3072 bits au moins."),
    "pq-tls12": (
        "TLS 1.2 encore permis", "CWE-327", "V12.1.1 (4.0.3 : V9.1.3)",
        "TLS 1.3 seul (le post-quantique n'existe qu'en TLS 1.3) ; appliqué par défaut, y compris côté public, "
        "sauf choix explicite `--compat-tls12`."),
    "pq-asym-at-rest": (
        "Données au repos chiffrées en asymétrique classique", "CWE-327", "V11.3.2, V11.3.3 (4.0.3 : V6.2.2)",
        "Si le même programme chiffre et déchiffre : AEAD symétrique 256 bits (XChaCha20-Poly1305 / AES-256-GCM), "
        "octet de version, clé maîtresse hors base (enveloppe KMS / TPM / HSM), migration des données existantes."),
    "pq-sign-classic": (
        "Signature des mises à jour seulement classique", "CWE-327", "V11.6.1 (4.0.3 : V6.2.2)",
        "Double signature Ed25519 + ML-DSA-65 (FIPS 204), les deux exigées à la vérification."),
    "pq-ca-p256": (
        "Autorité de certification en ECDSA P-256 ou en RSA de moins de 3072 bits", "CWE-326",
        "V11.6.1 (4.0.3 : V6.2.2)",
        "Chrome prévoit de ne plus faire confiance aux clés d'autorité ECDSA P-256 à partir du 15 mars 2027 "
        f"({CHROME_POST}, 3 déc. 2026) : PKI privée en ML-DSA, ou P-384 / RSA-3072 en attendant (RSA-2048 → 3072) ; "
        "certificats publics : vérifier la chaîne (`openssl s_client -showcerts`) et changer d'autorité si un "
        "maillon est en P-256."),
    "pq-p256": (
        "Clé ou échange en P-256 hors autorité", "CWE-326", "V11.6.1 (4.0.3 : V6.2.2)",
        "Passer en P-384 (CNSA 1.0) ; vérifier que chaque pair accepte P-384 ; refaire les clés déjà émises."),
    "pq-long-ca": (
        "Autorité de certification de très longue durée", "CWE-324", "V11.2.1 (4.0.3 : V6.2.2)",
        "Durée courte (365 jours au plus) + procédure de rotation écrite ; certificats de service ≤ 24 h "
        "renouvelés automatiquement."),
    "argon2-low-memory": (
        "Argon2 avec moins de 64 Mio de mémoire", "CWE-916", "V11.4.2 (4.0.3 : V2.4.1)",
        "64 Mio (65536 Kio) au minimum (le réglage par défaut de la crate argon2 n'en prend que 19) ; refaire le "
        "hachage à la prochaine connexion."),
    "pq-rsa-weak": (
        "Clé RSA de moins de 3072 bits", "CWE-326", "V11.2.3, V11.6.1",
        "3072 bits au moins en attendant (réécrit par `migrate-pq` quand la clé est générée ici) ; puis ML-DSA, ou "
        "hybride, dès que la bibliothèque du projet le permet ; refaire les clés déjà émises."),
    "pq-rsa-encrypt": (
        "Chiffrement RSA PKCS#1 v1.5 ou RSA brut", "CWE-780", "V11.3.1",
        "ML-KEM hybride (X25519MLKEM768) pour un échange avec un pair ; AEAD symétrique 256 bits si le même "
        "programme chiffre et déchiffre. Jamais réécrit automatiquement."),
    "pq-jwt-classic": (
        "JWT émis par l'application en RS256, ES256 ou EdDSA", "CWE-327", "V9.1.2, V11.6.1",
        "Sessions serveur ou jetons opaques aléatoires de 256 bits (déjà sûrs face au quantique) ; sinon RS384 "
        "avec une clé ≥ 3072 bits ou ES384 en attendant, puis ML-DSA dès qu'un format JWT post-quantique existe "
        "dans la bibliothèque."),
    "pq-jwt-third": (
        "JWT imposé par un tiers (suivi, hors de contrôle)", "CWE-327", "V9.1.2",
        "Algorithme fixé par le fournisseur (ex. GitHub, RS256) : à suivre, rien à changer ici ; passer au "
        "post-quantique dès que le fournisseur le propose."),
    "crypto-tls-old": (
        "TLS 1.0 ou 1.1 permis", "CWE-327", "V12.1.1",
        "TLS 1.3 seul (réécrit par `migrate-pq`) ; avec `--compat-tls12`, TLS 1.2 au plus bas, jamais 1.0 ni 1.1."),
    "crypto-cert-long": (
        "Certificat de longue durée (plus de 398 jours)", "CWE-324", "V11.1.1",
        "Certificat feuille : 90 jours au plus (47 jours visés), renouvelé automatiquement (ACME) ; rotation des "
        "clés écrite."),
}
WATCH_RULES = {"pq-jwt-third"}       # constats « suivi » : hors de contrôle, jamais réécrits ni bloquants
DEPLOY_INFO = ("Groupe d'échange de clés et chaîne de certificats non vérifiables depuis le code", "CWE-327",
               "V12.1.2 (4.0.3 : V9.1.2)",
               f"Sur le serveur déployé : `openssl s_client -connect <hôte>:443 -groups {HYBRID}` (le groupe doit être "
               "négocié) et `openssl s_client -connect <hôte>:443 -showcerts` (aucun maillon en P-256).")

CI = re.I
MLKEM_RE = re.compile(r"mlkem", CI)
MLDSA_RE = re.compile(r"ml[-_]?dsa", CI)
AEAD_RE = re.compile(r"xchacha20|chacha20poly1305|aes[-_]?256[-_]?gcm|Aes256Gcm", CI)
CA_RE = re.compile(r"\bis_ca\b|\bIsCA\b|\bIsCa\b|CA:\s*true|\bkeyCertSign\b|\broot[-_ ]?ca\b|\bca\.(?:key|crt|pem)\b"
                   r"|\breq\b.*\s-x509\b", CI)
ARGON_RE = re.compile(r"argon2", CI)
NEAR_UPDATE_RE = re.compile(r"update|release|verif", CI)
# Protocoles qui imposent P-256 (hors de contrôle) : aucune réécriture P-256 dans un fichier qui en parle.
INTEROP_RE = re.compile(r"\bjwt\b|\bes256\b|webauthn|passkey|credentials\.(?:create|get)|\bjose\b|\bcose\b"
                        r"|\bfido|vapid|web[-_ ]?push|\bapns\b|\bfcm\b", CI)
# Constante de vérification (signature venue d'un pair) : ambiguë, jamais réécrite.
P256_VERIFY_RE = re.compile(r"ECDSA_P" r"256_SHA256_(?:ASN1|FIXED)\b")
TLS_SERVER_RE = re.compile(r"\brustls\b|axum[_-]server|\bpingora\b|\btls\.Config\s*\{|https\.createServer"
                           r"|\bssl_certificate\b|\blisten\s+[^;\n]*\bssl\b|ServerConfig::builder")
CONT_CHARS = ("\\", "`", "^")

# Motifs (fragments assemblés pour que Kosmos ne se signale pas lui-même quand il scanne ses propres scripts).
# P-256 n'est repéré que sous une forme de code : nom de courbe OpenSSL, chaîne qui vaut exactement la courbe,
# identifiant ou constante, crate `p256`. Une mention en prose (commentaire, message) n'est pas un constat.
P256_RE = re.compile(r"(?i:prime" r"256v1|secp" r"256r1)|(['\"`])P-?" r"256\1|ec_paramgen_curve:P-?" r"256\b"
                     r"|(?<![A-Za-z0-9_])P" r"256(?![0-9A-Za-z_])|_P" r"256(?:_|\b)|\bp" r"256::|^\s*p" r"256\s*=")
TLS_DIRECTIVE_RE = re.compile(r"ssl_ecdh_curve|ssl_conf_command|ecdhCurve|CurvePreferences|SecP256r1MLKEM", CI)
NGX_ECDH_RE = re.compile(r"^(\s*)ssl_ecdh" r"_curve\s+[^;#]*;")
NGX_GROUPS_RE = re.compile(r"^(\s*)ssl_conf_command\s+Gr" r"oups\s+[^;#]*;")
NGX_PROTO_RE = re.compile(r"^(\s*)ssl_proto" r"cols\b([^;#]*);")
OLD_TLS_RE = re.compile(r"\bTLSv1(?:\.[012])?(?![.\d])")
RS_RING_RE = re.compile(r"rustls::crypto::r" r"ing\b")
RS_RING_PROVIDER = "rustls::crypto::r" "ing::default_provider()"
RS_TLS12_RE = re.compile(r"rustls::version::TLS" r"12\b")
GO_CURVES_RE = re.compile(r"\bCurvePref" r"erences\s*:?=?\s*\[\]tls\.CurveID\{")
GO_MIN_RE = re.compile(r"\b(MinVer" r"sion\s*:?=?\s*)tls\.VersionTLS1([012])\b")
NODE_ECDH_RE = re.compile(r"\becdh" r"Curve\s*:")
NODE_ECDH_LIT_RE = re.compile(r"(\becdh" r"Curve\s*:\s*)(['\"`])([^'\"`]*)\2")
NODE_MIN_RE = re.compile(r"(\bminVer" r"sion\s*:\s*)(['\"`])TLSv1(\.[012])?\2")
OLDER_TLS_RE = re.compile(r"\bTLSv1(?:\.[01])?(?![.\d])")          # TLS 1.0 / 1.1 (nginx)
PY_MIN_RE = re.compile(r"(\bminimum_" r"version\s*=\s*ssl\.TLSVersion\.)(TLSv1(?:_[123])?|MINIMUM_SUPPORTED)\b")
PY_PROTO_RE = re.compile(r"\bssl\.PROTOCOL_" r"TLSv1(_[12])?\b")
# Maximum de TLS sous 1.3 dans le fichier : relever le minimum seul le placerait au-dessus du maximum.
TLS_MAX_LOW_RE = re.compile(r"\bmaximum_" r"version\s*=\s*ssl\.TLSVersion\.(?:TLSv1(?:_[12])?|SSLv3)\b"
                            r"|\bMaxVer" r"sion\s*:?=?\s*tls\.Version(?:TLS1[012]|SSL30)\b"
                            r"|\bmaxVer" r"sion\s*:\s*['\"`]TLSv1(?:\.[012])?['\"`]"
                            r"|\bset_max_proto" r"_version\(\s*Some\(\s*(?:openssl::ssl::)?SslVersion::"
                            r"(?:TLS1(?:_[12])?|SSL3)\b")
RS_OSSL_MIN_RE = re.compile(r"(\bset_min_proto" r"_version\(\s*Some\(\s*(?:openssl::ssl::)?SslVersion::)"
                            r"(TLS1(?:_[123])?|SSL3)\b")
CARGO_FEATURES_RE = re.compile(r"(features\s*=\s*\[)([^\]]*)(\])")
ASYM_RE = re.compile(r"age::x2[5]519|x2[5]519::Identity|crypto_box_s[e]al|seal[e]d_box|Seal[e]dBox"
                     r"|box\.SealAnon[y]mous")
SIGN_RE = re.compile(r"\bminisi[g]n\b|ed25519[-_]da[l]ek|\bEd2[5]519\b", CI)
TAURI_PUBKEY_RE = re.compile(r"\"pub" r"key\"\s*:")
DAYS_RE = re.compile(r"(-days[\"']?\s*,?\s*[\"']?)(\d+)")
RS_DAYS_RE = re.compile(r"(Duration::da" r"ys\(\s*)(\d[\d_]*)(\s*\))")
GO_ADDDATE_RE = re.compile(r"(\.AddDa" r"te\(\s*)(\d+)(\s*,)")
YEARS_RE = re.compile(r"\b(?:[5-9]|[1-9]\d)\s*(?:ans|years)\b", CI)
# `Params::new(m, …)` : le chemin qui précède dit de quelle crate il s'agit (argon2, scrypt…).
ARGON_PARAMS_RE = re.compile(r"((?:\b[A-Za-z_][\w]*::)*)(Params::ne" r"w\(\s*)(\d[\d_]*)(?=\s*,)")
ARGON_IMPORT_RE = re.compile(r"use\s+argon2::(?:\{[^}]*\bParams\b|Params\b)")
OTHER_PARAMS_RE = re.compile(r"use\s+(?!argon2\b)\w+::(?:\{[^}]*\bParams\b|Params\b)|\b(?!argon2::)\w+::Params::ne" r"w\(")
# Argon2 employé comme dérivation de clé pour des données chiffrées : changer m change la clé (données perdues).
ARGON_KDF_RE = re.compile(r"hash_password_into|\bderive_?key|\bkdf\b|\bencrypt|\bdecrypt|\bcipher\b|\braw:\s*true"
                          r"|hash_raw|\braw\s*=\s*True", CI)
ARGON_COST_RE = re.compile(r"(\b(?:memory" r"Cost\s*:|memory_" r"cost\s*=)\s*)(\d[\d_]*)(?=\s*(?:[,)};]|$|//|#))")
# Réglage par défaut de la crate argon2 (19 Mio) : réécrit en paramètres explicites seulement pour un hachage de
# mot de passe certain sur la ligne ; jamais pour une dérivation de clé.
ARGON_DEFAULT_RE = re.compile(r"\bArgon2::" r"default\(\)")
ARGON_HASH_RE = re.compile(r"\.hash_pass" r"word\(")
ARGON_VERIFY_RE = re.compile(r"\.verify_pass" r"word\(")
ARGON_EXPLICIT = ("Argon2::new(argon2::Algorithm::Argon2id, argon2::Version::V0x13, "
                  "argon2::Params::new(65536, 2, 1, None).expect(\"paramètres Argon2 valides\"))")

# --- RSA : seules les tailles d'une clé GÉNÉRÉE ici sont relevées (une clé chargée ou contrôlée n'est pas touchée).
RSA_MIN = 3072
RSA_GEN_RES = (   # (motif, contexte RSA exigé autour de la ligne)
    (re.compile(r"\brsa" r":(\d{3,5})\b"), False),                                      # openssl -newkey
    (re.compile(r"\brsa_keygen" r"_bits:(\d{3,5})\b"), False),                           # openssl -pkeyopt
    (re.compile(r"\bRsaPrivate" r"Key::new\([^;]*?,\s*(\d{3,5})\s*\)"), False),         # Rust, crate rsa
    (re.compile(r"\brsa\.Generate" r"Key\([^;]*?,\s*(\d{3,5})\s*\)"), False),           # Go
    (re.compile(r"\bRSA\.gener" r"ate\(\s*(\d{3,5})\b"), False),                         # Python pycryptodome
    (re.compile(r"(?:RSACryptoService" r"Provider|RSA\.Cre" r"ate)\(\s*(\d{3,5})\s*\)"), False),   # .NET
    (re.compile(r"-t\s+rsa\b[^\n&;|]*?\s-b\s+(\d{3,5})\b"), False),                      # ssh-keygen
    (re.compile(r"-b\s+(\d{3,5})\b[^\n&;|]*?\s-t\s+rsa\b"), False),
)
# Taille passée en paramètre : réécrite seulement si l'appel de génération est sur la même ligne (sinon ce peut
# être un seuil de contrôle d'une clé existante) ; jamais dans une signature de fonction.
RSA_PARAM_RES = (
    re.compile(r"\bmodulus" r"Length\s*:\s*(\d{3,5})\b"),                                  # Node
    re.compile(r"\bkey_" r"size\s*=\s*(\d{3,5})\b"),                                        # Python cryptography
    re.compile(r"\bKey" r"Size\s*=(?!=)\s*(\d{3,5})\b"),                                    # .NET
)
RSA_GEN_CALL_RE = re.compile(r"\bgenerate_private" r"_key\(|\bgenerateKeyPair(?:Sync)?\(|\.generate" r"Key\("
                             r"|\bnew\s+RSA\w*\(|\bRSA\.Cre" r"ate\(")
SIGNATURE_RE = re.compile(r"^\s*(?:async\s+)?(?:def|function|fn|func)\b|\bfunction\s*\w*\s*\("
                          r"|^\s*(?:public|private|protected|internal|static)\b[^=(]*\(")
# openssl gen-rsa : seule la taille écrite en dernier argument de sa propre commande (jusqu'à &&, ||, ;, | ou >).
GENRSA_RE = re.compile(r"\bgenr" r"sa\b")
CMD_END_RE = re.compile(r"&&|\|\||[;|>]|\s#")
RSA_CTX_RE = re.compile(r"rsa", CI)
# Chiffrement RSA PKCS#1 v1.5 ou brut : jamais réécrit (agent).
RSA_ENC_RE = re.compile(r"\bPkcs1v15" r"Encrypt\b|\bpkcs1v15::" r"Encrypt|\b(?:Encrypt|Decrypt)" r"PKCS1v15\b"
                        r"|RSA/(?:ECB|None)/(?:PKCS1|No)" r"Padding|\bCipher(?:\.|\s+import\s+)PKCS1" r"_v1_5\b")
RSA_PAD_RE = re.compile(r"\bRSA_PKCS1" r"_PADDING\b|\bRSA_NO" r"_PADDING\b|\bpadding\.PKCS1" r"v15\(\)")
ENC_CTX_RE = re.compile(r"encrypt|decrypt", CI)
SIGN_CTX_RE = re.compile(r"\bsign|verify", CI)
# JWT signé par l'application (jamais le code qui vérifie le jeton d'un fournisseur).
JWT_ALGS = r"(RS" r"256|ES" r"256|Ed" r"DSA)"
JWT_SIGN_RES = (
    re.compile(r"\bHeader::new\(\s*(?:jsonwebtoken::)?Algorithm::" + JWT_ALGS + r"\b"),          # Rust : encode
    re.compile(r"\bjwt\.encode\([^\n]*\balgorithm\s*=\s*['\"]" + JWT_ALGS + r"['\"]"),            # PyJWT
    re.compile(r"\bjwt\.New(?:WithClaims)?\(\s*jwt\.SigningMethod" + JWT_ALGS + r"\b"),            # Go
    re.compile(r"\bjwt\.sign\([^\n]*\b(?:algorithm|alg)\s*:\s*['\"`]" + JWT_ALGS + r"['\"`]"),      # jsonwebtoken
    re.compile(r"\bnew\s+Sign" r"JWT\([^\n]*\balg\s*:\s*['\"`]" + JWT_ALGS + r"['\"`]"),            # jose
)
# Début d'un appel qui signe un JWT : seul l'appel qui englobe la ligne (ou, options à part, le plus proche) compte.
JWT_CALL_RE = re.compile(r"\b(?:jwt\.)?encode\(|\bjwt\.New(?:WithClaims)?\(|\bjwt\.sign\(|\bnew\s+Sign" r"JWT\("
                         r"|\bjose\.\w*[Ss]ign\w*\(|\.sign\(|\bsign\(|\bcreateSign\(")
JWT_OPT_RE = re.compile(r"\b(?:algorithm|alg)\s*:\s*['\"`]" + JWT_ALGS + r"['\"`]")             # JS : sign()
JWT_VERIFY_RE = re.compile(r"verify|decode|Validation::|algorithms", CI)
# Fournisseur qui impose l'algorithme : nom entier (pas « pineapple »), cherché dans l'appel et ses arguments.
# Bornes : début de mot ou de segment camelCase (`githubKey`, `vapidSubject`), jamais au milieu d'un mot.
JWT_THIRD_RE = re.compile(r"(?:(?<![A-Za-z])|(?<=[a-z])(?=[A-Z]))(?i:github|apple|app[-_ ]?store|apns|google"
                          r"|firebase|fcm|okta|auth0|azure|entra|microsoft|keycloak|cognito|salesforce|slack"
                          r"|docusign|vapid|web[-_ ]?push)(?:(?![A-Za-z])|(?<=[a-z])(?=[A-Z]))")
JWT_NOTE = "JWT signé ici : sessions serveur ou jetons opaques, sinon RS384/ES384"
# Durée d'un certificat émis par rcgen (hors autorité, que `pq-long-ca` couvre).
NOT_AFTER_RE = re.compile(r"\bnot_" r"after\b")
YMD_RE = re.compile(r"date_time_" r"ymd\(\s*(\d{4})\s*,\s*(\d{1,2})\s*,\s*(\d{1,2})\s*\)")
CERT_MAX_DAYS, CERT_DAYS = 398, 90

# Réécritures P-256 reconnues (appel crypto ou constante) ; tout le reste est ambigu.
P256_REWRITES = [
    (re.compile(r"\b((?:PKCS_)?ECDSA_)P" r"256_SHA256"), r"\1P384_SHA384"),
    (re.compile(r"\bECDH_P" r"256\b"), "ECDH_P384"),
    (re.compile(r"\b(elliptic|ecdh)\.P" r"256\(\)"), r"\1.P384()"),
    (re.compile(r"\bec\.SECP" r"256R1\(\)"), "ec.SECP384R1()"),
    (re.compile(r"(createECDH\(\s*)(['\"`])(?:prime" r"256v1|secp" r"256r1|P-" r"256)\2"), r"\1\2secp384r1\2"),
]
P256_CURVE_LIT_RE = re.compile(r"(\bnamedCurve\s*:\s*)(['\"`])(P-" r"256|prime" r"256v1|secp" r"256r1)\2")
P256_OPENSSL_RE = re.compile(r"(-name\s+|ec_paramgen_curve:)(prime" r"256v1|secp" r"256r1|P-" r"256)\b")


class Ctx:
    def __init__(self, rel, ext, name, lines):
        self.rel, self.ext, self.name, self.lines = rel, ext, name, lines
        text = "".join(lines)
        self.ca = bool(CA_RE.search(text))
        self.argon = bool(ARGON_RE.search(text))
        self.argon_import = bool(ARGON_IMPORT_RE.search(text))
        self.other_params = bool(OTHER_PARAMS_RE.search(text))
        self.kdf = self.argon and bool(ARGON_KDF_RE.search(text) or AEAD_RE.search(text))
        self.mldsa = bool(MLDSA_RE.search(text))
        self.aead = bool(AEAD_RE.search(text))
        self.interop = bool(INTEROP_RE.search(text))
        self.tls_max_low = bool(TLS_MAX_LOW_RE.search(text))
        self.tauri_updater = name.lower() == "tauri.conf.json" and '"updater"' in text
        self.sections = []
        section = ""
        for line in lines:
            m = re.match(r"\s*\[+([^\]]+)\]+", line)
            if m and name.lower() == "cargo.toml":
                section = m.group(1).strip()
            self.sections.append(section)

    def comment(self):
        if self.ext in (".bat", ".cmd"):
            return "REM "
        if self.ext in SHELL or self.ext in (".py", ".conf", ".toml", ".yaml", ".yml") or self.name == "Makefile":
            return "# "
        return "// "


def _body(line):
    """(contenu, fin de ligne) d'une ligne lue avec keepends=True."""
    stripped = line.rstrip("\r\n")
    return stripped, line[len(stripped):]


def _hit(rule, idx, line, new=None, kind="auto", insert=None, note=""):
    return {"rule": rule, "idx": idx, "line": line, "new": new, "kind": kind if new is not None
            or kind in ("kept", "watch") else "manual", "insert": insert, "note": note}


def _continued(lines, i):
    """Vrai si la ligne i continue sur la suivante ou prolonge la précédente (\\, ` ou ^ en fin de ligne)."""
    own = _body(lines[i])[0].rstrip().endswith(CONT_CHARS)
    prev = i > 0 and _body(lines[i - 1])[0].rstrip().endswith(CONT_CHARS)
    return own or prev


def _with_comment(ctx, i, new):
    """Ajoute le renvoi vers la procédure de rotation : en fin de ligne, ou au-dessus de la commande si la ligne
    fait partie d'une commande sur plusieurs lignes (un commentaire après « \\ » casserait la commande).
    En .bat / .cmd, toujours sur sa propre ligne : « REM » en fin de ligne serait passé en argument."""
    mark = ctx.comment()
    if not _continued(ctx.lines, i) and ctx.ext not in (".bat", ".cmd"):
        return new + f"  {mark}{ROTATION_NOTE}", None
    s = i
    while s > 0 and _body(ctx.lines[s - 1])[0].rstrip().endswith(CONT_CHARS):
        s -= 1
    indent = re.match(r"\s*", ctx.lines[s]).group(0)
    return new, (s, f"{indent}{mark}{ROTATION_NOTE}")


def _cargo_features(body):
    m = CARGO_FEATURES_RE.search(body)
    if not m:
        return None
    feats = re.findall(r"\"([^\"]+)\"", m.group(2))
    if "ring" not in feats:
        return None
    out = [f for f in feats if f != "ring"]
    for extra in ("aws_lc_rs", "prefer-post-quantum"):
        if extra not in out:
            out.append(extra)
    return body[:m.start(2)] + ", ".join(f'"{f}"' for f in out) + body[m.end(2):]


def _p256_rewrite(ctx, body):
    if ctx.interop or P256_VERIFY_RE.search(body):
        return None
    new = body
    for rx, repl in P256_REWRITES:
        new = rx.sub(repl, new)
    new = P256_CURVE_LIT_RE.sub(lambda m: m.group(1) + m.group(2) + ("P-384" if m.group(3).startswith("P")
                                                                     else "secp384r1") + m.group(2), new)
    if ctx.ext in SHELL or "openssl" in body.lower() or ctx.name == "Makefile":
        new = P256_OPENSSL_RE.sub(lambda m: m.group(1) + ("P-384" if m.group(1).startswith("ec_") else "secp384r1"),
                                  new)
    return new if new != body and not P256_RE.search(new) else None


def analyze_lines(rel, ext, name, lines, compat=False):
    """Constats post-quantiques d'un fichier, avec la réécriture proposée (`new`) quand elle est sûre."""
    ctx = Ctx(rel, ext, name, lines)
    hits = []
    for i, raw in enumerate(lines):
        body, _ = _body(raw)
        if i == 0 and body.startswith(BOM):        # BOM UTF-8 : invisible pour les motifs, gardé à l'écriture
            body = body[1:]
        if len(body) > 2000:
            continue
        mlkem = bool(MLKEM_RE.search(body))
        # --- échange de clés TLS
        if ext == ".conf" and not mlkem:
            for rx, kw in ((NGX_ECDH_RE, "ssl_ecdh" "_curve"), (NGX_GROUPS_RE, "ssl_conf_command Gr" "oups")):
                m = rx.search(body)
                if m:
                    hits.append(_hit("pq-tls-classic", i, body, rx.sub(lambda mm: f"{mm.group(1)}{kw} {HYBRID_LIST};",
                                                                        body, count=1)))
            if re.match(r"\s*(ssl_ecdh" r"_curve|ssl_conf_command\s+Gr" r"oups)\b", body) and not hits_on(hits, i):
                hits.append(_hit("pq-tls-classic", i, body))            # directive sur plusieurs lignes
        if ext == ".rs" and RS_RING_RE.search(body):
            new = body.replace(RS_RING_PROVIDER, "rustls::crypto::aws_lc_rs::default_provider()")
            hits.append(_hit("pq-tls-classic", i, body, new if not RS_RING_RE.search(new) else None))
        if name.lower() == "cargo.toml" and '"ring"' in body:
            is_rustls = re.match(r"\s*rustls\s*=", body) or (ctx.sections[i].split(".")[-1] == "rustls"
                                                              and re.match(r"\s*features\s*=", body))
            if is_rustls:
                hits.append(_hit("pq-tls-classic", i, body, _cargo_features(body)))
        if ext == ".go" and GO_CURVES_RE.search(body) and not mlkem:
            m = GO_CURVES_RE.search(body)
            if "}" in body[m.end():]:
                hits.append(_hit("pq-tls-classic", i, body, body[:m.end()] + f"tls.{HYBRID}, " + body[m.end():]))
            else:
                block = "".join(lines[i:i + 20])
                if not MLKEM_RE.search(block.split("}", 1)[0]):
                    hits.append(_hit("pq-tls-classic", i, body))
        if ext in JS and NODE_ECDH_RE.search(body) and not mlkem:
            m = NODE_ECDH_LIT_RE.search(body)
            hits.append(_hit("pq-tls-classic", i, body,
                             NODE_ECDH_LIT_RE.sub(lambda mm: f"{mm.group(1)}{mm.group(2)}{HYBRID_LIST}{mm.group(2)}",
                                                  body, count=1) if m else None))
        # --- versions de TLS : 1.0 / 1.1 (`crypto-tls-old`, jamais gardées) et 1.2 (`pq-tls12`)
        tv = _tls_version(ext, body)
        if tv and ctx.tls_max_low:
            note = ("version maximale de TLS sous 1.3 dans ce fichier : relever le minimum seul la dépasserait ; "
                    "régler minimum et maximum ensemble")
            if tv[0] == "old":
                hits.append(_hit("crypto-tls-old", i, body, note=note))
            elif compat:
                hits.append(_hit("pq-tls12", i, body, kind="kept", note="gardé : --compat-tls12"))
            else:
                hits.append(_hit("pq-tls12", i, body, note=note))
        elif tv and tv[0] == "old":
            _, to13, to12 = tv
            hits.append(_hit("crypto-tls-old", i, body, to12 if compat else to13))
            if compat and to12:
                hits.append(_hit("pq-tls12", i, body, kind="kept", note="gardé : --compat-tls12"))
        elif tv:
            if compat:
                hits.append(_hit("pq-tls12", i, body, kind="kept", note="gardé : --compat-tls12"))
            else:
                hits.append(_hit("pq-tls12", i, body, tv[1]))
        # --- données au repos, signatures
        if ext in ({".rs", ".py", ".go"} | JS) and ASYM_RE.search(body) and not ctx.aead:
            hits.append(_hit("pq-asym-at-rest", i, body))
        if SIGN_RE.search(body) and not ctx.mldsa and not MLDSA_RE.search(body) and ext != ".conf":
            window = "".join(lines[max(0, i - 5):i + 6])
            if NEAR_UPDATE_RE.search(window):
                hits.append(_hit("pq-sign-classic", i, body))
        if ctx.tauri_updater and TAURI_PUBKEY_RE.search(body) and not ctx.mldsa:
            hits.append(_hit("pq-sign-classic", i, body))
        # --- P-256
        if P256_RE.search(body) and not mlkem and not TLS_DIRECTIVE_RE.search(body):
            hits.append(_hit("pq-ca-p256" if ctx.ca else "pq-p256", i, body, _p256_rewrite(ctx, body)))
        # --- autorité de longue durée
        if ctx.ca:
            hits += _long_ca(ctx, i, body)
        # --- Argon2
        if ctx.argon:
            hit = _argon(ctx, i, body)
            if hit:
                hits.append(hit)
        # --- RSA, JWT, durée des certificats
        hit = _rsa(ctx, i, body)
        if hit:
            hits.append(hit)
        if RSA_ENC_RE.search(body):
            hits.append(_hit("pq-rsa-encrypt", i, body))
        elif RSA_PAD_RE.search(body):
            window = "".join(lines[max(0, i - 3):i + 4])
            if ENC_CTX_RE.search(window) or not SIGN_CTX_RE.search(window):
                hits.append(_hit("pq-rsa-encrypt", i, body, note="" if ENC_CTX_RE.search(window)
                                 else "remplissage RSA sans appel visible : chiffrement ou signature, à vérifier"))
        hit = _jwt(ctx, i, body)
        if hit:
            hits.append(hit)
        if ext == ".rs" and not ctx.ca and NOT_AFTER_RE.search(body):
            hit = _cert_long(i, body)
            if hit:
                hits.append(hit)
    return hits


def _tls_version(ext, body):
    """(« old » ou « 12 », réécriture en TLS 1.3, réécriture en TLS 1.2) ; réécriture None = ligne pour l'agent."""
    if ext == ".conf":
        m = NGX_PROTO_RE.search(body)
        if m and OLD_TLS_RE.search(m.group(2)):
            to13 = NGX_PROTO_RE.sub(lambda mm: f"{mm.group(1)}ssl_proto" "cols TLSv1.3;", body, count=1)
            if OLDER_TLS_RE.search(m.group(2)):
                return "old", to13, NGX_PROTO_RE.sub(lambda mm: f"{mm.group(1)}ssl_proto" "cols TLSv1.2 TLSv1.3;",
                                                     body, count=1)
            return "12", to13, None
    if ext == ".rs" and RS_TLS12_RE.search(body):
        return "12", (None if body.lstrip().startswith("use ") else _rs_drop_tls12(body)) or None, None
    if ext == ".rs" and RS_OSSL_MIN_RE.search(body):
        old = RS_OSSL_MIN_RE.search(body).group(2) != "TLS1_2"
        if RS_OSSL_MIN_RE.search(body).group(2) == "TLS1_3":
            return None
        sub = lambda v: RS_OSSL_MIN_RE.sub(lambda mm: mm.group(1) + v, body)  # noqa: E731
        return ("old" if old else "12"), sub("TLS1_3"), sub("TLS1_2")
    if ext == ".go" and GO_MIN_RE.search(body):
        old = GO_MIN_RE.search(body).group(2) in "01"
        sub = lambda v: GO_MIN_RE.sub(lambda mm: mm.group(1) + "tls.Version" + v, body)  # noqa: E731
        return ("old" if old else "12"), sub("TLS13"), sub("TLS12")
    if ext in JS and NODE_MIN_RE.search(body):
        old = NODE_MIN_RE.search(body).group(3) in (None, ".0", ".1")
        sub = lambda v: NODE_MIN_RE.sub(lambda mm: f"{mm.group(1)}{mm.group(2)}{v}{mm.group(2)}", body)  # noqa: E731
        return ("old" if old else "12"), sub("TLSv1.3"), sub("TLSv1.2")
    if ext == ".py":
        m = PY_MIN_RE.search(body)
        if m and m.group(2) != "TLSv1_3":
            sub = lambda v: PY_MIN_RE.sub(lambda mm: mm.group(1) + v, body)  # noqa: E731
            return ("12" if m.group(2) == "TLSv1_2" else "old"), sub("TLSv1_3"), sub("TLSv1_2")
        m = PY_PROTO_RE.search(body)
        if m:                                   # protocole fixe : pas de réécriture d'une ligne sûre
            return ("12" if m.group(1) == "_2" else "old"), None, None
    return None


def _weak(n):
    return 512 <= n < RSA_MIN


def _rsa(ctx, i, body):
    """Clé RSA générée sous 3072 bits : réécrite en 3072 quand la génération est certaine sur la ligne ; sinon
    (taille absente, appel ailleurs, fichier lié à un protocole tiers) : pour l'agent, jamais réécrite."""
    spans, unsure = set(), None
    for rx, _ in RSA_GEN_RES:
        for m in rx.finditer(body):
            if _weak(int(m.group(1))):
                spans.add(m.span(1))
    code = _code(ctx, body)
    for m in GENRSA_RE.finditer(code if body.startswith(code) else body):    # pas dans un commentaire
        seg = body[m.end():]
        end = CMD_END_RE.search(seg)
        seg = seg[:end.start()] if end else seg
        toks = list(re.finditer(r"\S+", seg))
        if toks and re.fullmatch(r"\d{3,5}", toks[-1].group()):
            if _weak(int(toks[-1].group())):
                spans.add((m.end() + toks[-1].start(), m.end() + toks[-1].end()))
        else:
            unsure = ("taille absente ou illisible après la commande (OpenSSL prend 2048 bits par défaut) : "
                      "écrire 3072 à la main")
    if not SIGNATURE_RE.search(body):
        window = "".join(ctx.lines[max(0, i - 4):i + 2])
        for rx in RSA_PARAM_RES:
            for m in rx.finditer(body):
                if not _weak(int(m.group(1))) or not RSA_CTX_RE.search(window):
                    continue
                if RSA_GEN_CALL_RE.search(body):
                    spans.add(m.span(1))
                else:
                    unsure = ("taille RSA sans appel de génération sur la même ligne : génération ou seuil de "
                              "contrôle d'une clé existante ? à vérifier, jamais réécrit")
    if not spans and not unsure:
        return None
    rule = "pq-ca-p256" if ctx.ca else "pq-rsa-weak"
    if unsure:
        return _hit(rule, i, body, note=unsure)
    if ctx.interop:
        return _hit(rule, i, body, note="fichier lié à un protocole tiers (JWT, WebAuthn…) : taille de clé à "
                                        "vérifier avec chaque pair")
    new = body
    for a, b in sorted(spans, reverse=True):
        new = new[:a] + str(RSA_MIN) + new[b:]
    return _hit(rule, i, body, new)


def _jwt(ctx, i, body):
    """JWT signé ici en RS256 / ES256 / EdDSA : pour l'agent ; imposé par un tiers (GitHub…) : « suivi »."""
    if JWT_VERIFY_RE.search(body):
        return None
    m = next((m for m in (rx.search(body) for rx in JWT_SIGN_RES) if m), None)
    opt = m or JWT_OPT_RE.search(body)
    if not opt:
        return None
    code = [_code(ctx, x.rstrip("\r\n")) for x in ctx.lines]
    call = _sign_call(code, i, opt.start(1))
    if call is None and not m:
        return None                                # options sans appel qui signe à proximité
    if JWT_THIRD_RE.search(call if call is not None else code[i]):
        return _hit("pq-jwt-third", i, body, kind="watch", note="algorithme imposé par un tiers : suivi")
    # Doute : fournisseur nommé près de l'appel (commentaire, ligne voisine), hors des autres appels qui signent.
    near = [x for j, x in enumerate(ctx.lines[max(0, i - 10):i + 4], max(0, i - 10))
            if j == i or not JWT_CALL_RE.search(code[j])]
    if JWT_THIRD_RE.search("".join(near)):
        return _hit("pq-jwt-classic", i, body, note=JWT_NOTE + " ; tiers possible (fournisseur nommé près de "
                                                              "l'appel, pas dedans) : à confirmer")
    return _hit("pq-jwt-classic", i, body, note=JWT_NOTE)


def _code(ctx, line):
    """Ligne sans son commentaire (une URL `https://` n'en est pas un)."""
    line = re.sub(r"/\*.*?\*/", "", line)
    if ctx.ext in SHELL or ctx.ext in (".py", ".conf", ".toml", ".yaml", ".yml"):
        return re.sub(r"(?:^|\s)#.*$", "", line)
    if re.match(r"\s*(?:\*|/\*)", line):
        return ""
    return re.sub(r"(?<![:\w'\"])//.*$", "", line)


def _call_from(code, j, start, limit=8):
    """(texte, (ligne, colonne) de fin) de l'appel qui commence en code[j][start] : parenthèses suivies, appels
    chaînés compris (`.setProtectedHeader(…).sign(…)`), arrêt au `;` hors parenthèses."""
    out, depth, opened = [], 0, False
    for k in range(j, min(len(code), j + limit)):
        base = start if k == j else 0
        line = code[k][base:]
        for c_i, ch in enumerate(line):
            if ch == ";" and depth == 0:
                return "".join(out), (k, base + c_i)
            out.append(ch)
            if ch == "(":
                depth, opened = depth + 1, True
            elif ch == ")":
                depth -= 1
                if opened and depth == 0:
                    rest = line[c_i + 1:].lstrip()
                    nxt = rest or next((code[n].lstrip() for n in range(k + 1, min(len(code), k + 3))
                                        if code[n].strip()), "")
                    if not nxt.startswith("."):
                        return "".join(out), (k, base + c_i)
        out.append("\n")
    return "".join(out), (min(len(code), j + limit) - 1, 10 ** 6)


def _sign_call(code, i, pos):
    """Texte de l'appel qui signe : celui qui englobe la position `pos` de la ligne i (le plus proche), sinon le
    premier appel qui suit (options déclarées à part) ; None si aucun."""
    for j in range(i, max(-1, i - 6), -1):
        starts = [mm.start() for mm in JWT_CALL_RE.finditer(code[j]) if j < i or mm.start() < pos]
        for st in reversed(starts):
            text, end = _call_from(code, j, st)
            if end >= (i, pos):
                return text
    for j in range(i, min(len(code), i + 6)):
        for mm in JWT_CALL_RE.finditer(code[j]):
            if j > i or mm.start() > pos:
                return _call_from(code, j, mm.start())[0]
    return None


def _cert_long(i, body):
    """Certificat rcgen de plus de 398 jours : toujours pour l'agent, jamais réécrit (un certificat déjà émis et
    stocké expirerait sans renouvellement automatique, qu'on ne peut pas constater avec certitude)."""
    m = RS_DAYS_RE.search(body)
    if m and int(m.group(2).replace("_", "")) > CERT_MAX_DAYS:
        return _hit("crypto-cert-long", i, body, note=f"durée de plus de {CERT_MAX_DAYS} jours : la ramener à "
                                                      f"{CERT_DAYS} jours au plus avec renouvellement automatique "
                                                      "(ACME) ; jamais réécrit : un certificat stocké expirerait")
    m = YMD_RE.search(body)
    if m:
        try:
            end = datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return _hit("crypto-cert-long", i, body, note="date de fin illisible")
        if (end - datetime.date.today()).days > CERT_MAX_DAYS:
            return _hit("crypto-cert-long", i, body, note="date de fin fixe : durée à ramener à 90 jours au plus "
                                                          "(émission et renouvellement automatiques)")
    return None


def _argon(ctx, i, body):
    """Argon2 sous 64 Mio : toutes les occurrences de la ligne ; seulement les appels qui sont bien Argon2 ;
    jamais de réécriture quand Argon2 dérive une clé de chiffrement (le changer rendrait les données illisibles)."""
    spans, unsure = [], None
    for m in ARGON_PARAMS_RE.finditer(body):
        prefix = m.group(1)
        if prefix and not prefix.lower().endswith("argon2::"):
            continue                               # scrypt::Params, pbkdf2::Params… : pas Argon2
        if int(m.group(3).replace("_", "")) >= 65536:
            continue
        if not prefix and not (ctx.argon_import and not ctx.other_params):
            # Params::new sans qualification : Argon2 probable, pas certain
            unsure = "`Params::new` sans qualification : Argon2 probable, non attribuable avec certitude"
            continue
        spans.append((m.start(3), m.end(3), "65536"))
    if ctx.ext == ".rs":
        for m in ARGON_DEFAULT_RE.finditer(body):
            if ARGON_VERIFY_RE.search(body) and not ARGON_HASH_RE.search(body):
                continue                           # vérification : les paramètres viennent du hachage stocké
            if ARGON_HASH_RE.search(body) and not ctx.kdf:
                spans.append((m.start(), m.end(), ARGON_EXPLICIT))
            else:
                unsure = unsure or ("Argon2 utilisé comme dérivation de clé" if ctx.kdf else
                                    "réglage par défaut d'Argon2 (19 Mio) : usage non certain sur cette ligne "
                                    "(hachage de mot de passe ou dérivation de clé ?)")
    if unsure:
        # Jamais ignoré (un réglage faible non mesuré ne doit pas passer ✅) ; jamais réécrit : l'agent tranche.
        return _hit("argon2-low-memory", i, body, note=unsure)
    for m in ARGON_COST_RE.finditer(body):
        if int(m.group(2).replace("_", "")) < 65536:
            spans.append((m.start(2), m.end(2), "65536"))
    if not spans:
        return None
    if ctx.kdf:
        return _hit("argon2-low-memory", i, body, note="Argon2 utilisé comme dérivation de clé")
    new = body
    for a, b, repl in sorted(spans, reverse=True):
        new = new[:a] + repl + new[b:]
    return _hit("argon2-low-memory", i, body, new)


def hits_on(hits, i):
    return any(h["idx"] == i for h in hits)


RS_VERSION_LIST_RE = re.compile(r"(&\s*\[|\bwith_protocol_versions\s*\()[^\]\);]*rustls::version::TLS" r"12\b")


def _rs_drop_tls12(body):
    """Retire TLS 1.2 d'une liste de versions (`&[…]`) ou d'un appel `(builder_)with_protocol_versions(…)`.
    Ailleurs (comparaison, `match`, constante isolée) : None, la ligne va à l'agent (changer la logique n'est
    jamais automatique)."""
    if not RS_VERSION_LIST_RE.search(body):
        return None
    new = re.sub(r"\s*,\s*&?rustls::version::TLS" r"12\b", "", body)
    new = re.sub(r"&?rustls::version::TLS" r"12\s*,\s*", "", new)
    new = new.replace("rustls::version::TLS" "12", "rustls::version::TLS13")
    return new


def _long_ca(ctx, i, body):
    out = []
    if ctx.ext in SHELL or "openssl" in body.lower() or ctx.ext in (".py", ".conf") or ctx.name == "Makefile":
        m = DAYS_RE.search(body)
        if m and int(m.group(2)) >= 1825:
            new, ins = _with_comment(ctx, i, body[:m.start(2)] + "365" + body[m.end(2):])
            out.append(_hit("pq-long-ca", i, body, new, insert=ins))
    if ctx.ext == ".rs":
        m = RS_DAYS_RE.search(body)
        if m and int(m.group(2).replace("_", "")) >= 1825:
            new, ins = _with_comment(ctx, i, body[:m.start(2)] + "365" + body[m.end(2):])
            out.append(_hit("pq-long-ca", i, body, new, insert=ins))
    if ctx.ext == ".go":
        m = GO_ADDDATE_RE.search(body)
        if m and int(m.group(2)) >= 5:
            new, ins = _with_comment(ctx, i, body[:m.start(2)] + "1" + body[m.end(2):])
            out.append(_hit("pq-long-ca", i, body, new, insert=ins))
    if not out and YEARS_RE.search(body):
        out.append(_hit("pq-long-ca", i, body))
    return out


def scan_text(rel, text, ext, name):
    """Constats au format de security_check.py : (règle, numéro de ligne 1-based, extrait)."""
    return [(h["rule"], h["idx"] + 1, h["line"].strip()) for h in analyze_lines(rel, ext, name,
                                                                                 text.splitlines(keepends=True))]


def is_tls_server(text):
    return bool(TLS_SERVER_RE.search(text))


def skipped(rel):
    return rel.startswith(SKIP_REL)


# ------------------------------------------------------------------ migration


def _ext(p):
    return p.suffix.lower() if p.suffix else (".env" if p.name.startswith(".env") else "")


THIRD_PARTY_DIRS = {"node_modules", "vendor", "third_party", "third-party", "external", "bower_components"}


def is_third_party(rel):
    """Fichier d'un tiers (skills épinglées de `.claude/`, mémoire et hooks `.agents/`, dossiers vendus) : jamais
    réécrit, une réécriture casserait ses empreintes ou serait écrasée à la mise à jour."""
    parts = rel.split("/")
    return parts[0] in (".claude", ".agents") or any(x in THIRD_PARTY_DIRS for x in parts[:-1])


def _load_safe_io():
    import importlib.util
    spec = importlib.util.spec_from_file_location("kosmos_safe_io", Path(__file__).with_name("safe_io.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# Écriture sûre (aucun lien, aucune jonction, rien hors de la cible) : module partagé `safe_io.py`.
SAFE_IO = _load_safe_io()
_is_junction = SAFE_IO.is_junction
outside = SAFE_IO.outside
UnsafeWrite = SAFE_IO.UnsafeWrite
unsafe_dest = SAFE_IO.unsafe_dest
safe_backup = SAFE_IO.safe_backup
safe_write_text = SAFE_IO.safe_write_text


def plan(root, walk, code_ext, compat=False):
    """Parcourt la cible : (réécritures par fichier, constats manuels, gardés, serveur TLS ?, tiers, liens, suivis)."""
    files, manual, kept, tls_server, third, links, watch = {}, [], [], False, [], [], []
    root = Path(root)
    for p in walk(root):
        rel = p.relative_to(root).as_posix()
        ext = _ext(p)
        if skipped(rel) or ext not in code_ext:
            continue
        if outside(root, p):
            links.append(rel)
            continue
        raw = p.read_bytes()
        unreadable = len(raw) > MAX_READ
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text, unreadable = raw.decode("utf-8", errors="replace"), True
        if is_tls_server(text):
            tls_server = True
        lines = text.splitlines(keepends=True)
        hits = analyze_lines(rel, ext, p.name, lines, compat)
        if not hits:
            continue
        if is_third_party(rel):
            third += [{"path": rel, "line": h["idx"] + 1, "rule": h["rule"], "before": h["line"].strip()} for h in hits]
            continue
        auto = []
        for h in hits:
            entry = {"path": rel, "line": h["idx"] + 1, "rule": h["rule"], "before": h["line"].strip()}
            if h["kind"] == "kept":
                kept.append({**entry, "note": h["note"]})
            elif h["kind"] == "watch":
                watch.append({**entry, "note": h["note"]})
            elif h["kind"] == "auto" and not unreadable:
                auto.append(h)
            else:
                manual.append({**entry, "reason": "fichier illisible en UTF-8 ou trop gros" if unreadable
                               else h["note"] or "ligne ambiguë : pas de réécriture mécanique sûre"})
        if auto:
            files[rel] = (p, lines, auto)
    return files, manual, kept, tls_server, third, links, watch


def apply_file(lines, hits):
    """Applique les réécritures d'un fichier (une par ligne, la dernière gagne si plusieurs règles se cumulent)."""
    out = list(lines)
    inserts = {}
    by_line = {}
    for h in hits:
        by_line.setdefault(h["idx"], []).append(h)
    changes = []
    for idx, items in sorted(by_line.items()):
        body, eol = _body(out[idx])
        bom = BOM if idx == 0 and body.startswith(BOM) else ""
        body = body[len(bom):]
        new = body
        for h in items:
            # chaque règle a calculé sa réécriture sur la ligne d'origine : on les enchaîne sur la ligne courante
            new = _reapply(h, new)
            if h["insert"]:
                inserts.setdefault(h["insert"][0], []).append(h["insert"][1])
        if new != body:
            out[idx] = bom + new + (eol or "")
            changes.append((idx, body, new, sorted({h["rule"] for h in items})))
    if inserts:
        result = []
        for i, line in enumerate(out):
            eol = _body(line)[1] or "\n"
            extra = inserts.get(i, [])
            if extra and i == 0 and line.startswith(BOM):   # le BOM reste en tête du fichier
                line, extra = line[1:], [BOM + extra[0]] + extra[1:]
            for c in extra:
                result.append(c + eol)
            result.append(line)
        out = result
    return out, changes


def _reapply(h, current):
    """Rejoue la réécriture de `h` sur `current` (identique à l'origine sauf si une autre règle a déjà réécrit)."""
    if current == h["line"]:
        return h["new"]
    # Deux règles sur une même ligne : appliquer la différence de h comme un remplacement de sous-chaîne.
    orig, new = h["line"], h["new"]
    start = 0
    while start < min(len(orig), len(new)) and orig[start] == new[start]:
        start += 1
    end = 0
    while end < min(len(orig), len(new)) - start and orig[-1 - end] == new[-1 - end]:
        end += 1
    # Élargir le contexte jusqu'à ce que le passage d'origine soit unique dans la ligne courante.
    for k in range(0, len(orig) + 1):
        a, b = max(0, start - k), min(len(orig), len(orig) - end + k)
        old_part = orig[a:b]
        new_part = orig[a:start] + new[start:len(new) - end] + orig[len(orig) - end:b]
        if old_part and current.count(old_part) == 1:
            return current.replace(old_part, new_part, 1)
        if a == 0 and b == len(orig):
            break
    return current


BACKEND_DEPS = {
    "cargo": {"axum", "actix-web", "rocket", "warp", "hyper", "pingora", "tonic"},
    "npm": {"express", "fastify", "koa", "hono", "@nestjs/core"},
    "py": {"django", "flask", "fastapi"},
}
NPM_DEP_KEYS = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
PY_NAME_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def _py_name(spec):
    m = PY_NAME_RE.match(spec or "")
    return m.group(1).lower().replace("_", "-") if m else None


_TOML_BARE = re.compile(r"[A-Za-z0-9_-]+")
_TOML_INT = re.compile(r"[+-]?(\d[\d_]*|0x[0-9A-Fa-f_]+|0o[0-7_]+|0b[01_]+)")
_TOML_HEX = re.compile(r"[0-9A-Fa-f]+")
_TOML_ESC = {"b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r", '"': '"', "\\": "\\"}


def _toml_fallback(text):
    """Lecteur TOML réduit pour Python 3.9 et 3.10 (sans `tomllib`) : tables, tableaux de tables, clés pointées ou
    entre guillemets, chaînes (simples, littérales, multilignes), tableaux, tables en ligne, nombres et booléens.
    Les dates restent du texte. Lève ValueError sur un fichier mal formé, comme `tomllib`."""
    s, i, n = text, 0, len(text)

    def skip(nl=False):
        nonlocal i
        while i < n:
            if s[i] in " \t" or (nl and s[i] in "\r\n"):
                i += 1
            elif s[i] == "#":
                while i < n and s[i] != "\n":
                    i += 1
            else:
                break

    def string():
        nonlocal i
        q = s[i]
        multi = s.startswith(q * 3, i)
        i += 3 if multi else 1
        if multi and s.startswith("\r\n", i):
            i += 2
        elif multi and s.startswith("\n", i):
            i += 1
        out = []
        while True:
            if i >= n or (not multi and s[i] in "\r\n"):
                raise ValueError("chaîne non fermée")
            if s.startswith(q * 3 if multi else q, i):
                i += 3 if multi else 1
                return "".join(out)
            c = s[i]
            if c == "\\" and q == '"':
                e = s[i + 1:i + 2]
                if e in _TOML_ESC:
                    out.append(_TOML_ESC[e])
                    i += 2
                elif e in ("u", "U"):
                    size = 4 if e == "u" else 8
                    hexa = s[i + 2:i + 2 + size]
                    if not _TOML_HEX.fullmatch(hexa or "-"):
                        raise ValueError("échappement \\u invalide")
                    cp = int(hexa, 16)
                    if cp > 0x10FFFF or 0xD800 <= cp <= 0xDFFF:    # hors Unicode ou demi-code (surrogate)
                        raise ValueError("code point invalide")
                    out.append(chr(cp))
                    i += 2 + size
                elif multi and e in ("\n", "\r", " ", "\t"):
                    i += 1
                    while i < n and s[i] in " \t\r\n":
                        i += 1
                else:
                    raise ValueError("échappement invalide")
            else:
                out.append(c)
                i += 1

    def key():
        nonlocal i
        parts = []
        while True:
            skip()
            if i < n and s[i] in "\"'":
                parts.append(string())
            else:
                m = _TOML_BARE.match(s, i)
                if not m:
                    raise ValueError("clé attendue")
                parts.append(m.group())
                i = m.end()
            skip()
            if i < n and s[i] == ".":
                i += 1
                continue
            return parts

    def value():
        nonlocal i
        skip()
        if i >= n:
            raise ValueError("valeur attendue")
        c = s[i]
        if c in "\"'":
            return string()
        if c == "[":
            i += 1
            arr = []
            while True:
                skip(True)
                if i < n and s[i] == "]":
                    i += 1
                    return arr
                arr.append(value())
                skip(True)
                if i < n and s[i] == ",":
                    i += 1
                elif i < n and s[i] == "]":
                    i += 1
                    return arr
                else:
                    raise ValueError("tableau non fermé")
        if c == "{":
            i += 1
            tbl = {}
            skip()
            if i < n and s[i] == "}":
                i += 1
                return tbl
            while True:
                k = key()
                if i >= n or s[i] != "=":
                    raise ValueError("« = » attendu")
                i += 1
                put(tbl, k, value())
                skip()
                if i < n and s[i] == ",":
                    i += 1
                elif i < n and s[i] == "}":
                    i += 1
                    return tbl
                else:
                    raise ValueError("table en ligne non fermée")
        m = re.compile(r"[^\s,\]\}#]+").match(s, i)
        if not m:
            raise ValueError("valeur attendue")
        i = m.end()
        raw = m.group()
        if raw in ("true", "false"):
            return raw == "true"
        try:
            # entier seulement en décimal ou 0x/0o/0b : « 1e10 » est un flottant (mantisse entière, exposant)
            return int(raw.replace("_", ""), 0) if _TOML_INT.fullmatch(raw) else float(raw.replace("_", ""))
        except ValueError:
            if re.match(r"\d{4}-\d\d-\d\d|\d\d:\d\d", raw):
                return raw          # date ou heure : gardée telle quelle
            raise

    def descend(tbl, parts, last_array=False):
        for j, part in enumerate(parts):
            nxt = tbl.get(part)
            if nxt is None:
                nxt = tbl[part] = [] if (last_array and j == len(parts) - 1) else {}
            if isinstance(nxt, list) and nxt and isinstance(nxt[-1], dict) and not (last_array and j == len(parts) - 1):
                nxt = nxt[-1]
            if not isinstance(nxt, (dict, list)):
                raise ValueError(f"clé « {part} » déjà définie")
            tbl = nxt
        return tbl

    def put(tbl, parts, v):
        tbl = descend(tbl, parts[:-1])
        if not isinstance(tbl, dict) or parts[-1] in tbl:
            raise ValueError(f"clé « {parts[-1]} » déjà définie")
        tbl[parts[-1]] = v

    root = cur = {}
    while True:
        skip(True)
        if i >= n:
            return root
        if s[i] == "[":
            arr = s.startswith("[[", i)
            i += 2 if arr else 1
            parts = key()
            if not s.startswith("]]" if arr else "]", i):
                raise ValueError("en-tête de table non fermé")
            i += 2 if arr else 1
            if arr:
                lst = descend(root, parts, last_array=True)
                if not isinstance(lst, list):
                    raise ValueError("tableau de tables attendu")
                lst.append({})
                cur = lst[-1]
            else:
                cur = descend(root, parts)
                if not isinstance(cur, dict):
                    raise ValueError("table attendue")
        else:
            k = key()
            if i >= n or s[i] != "=":
                raise ValueError("« = » attendu")
            i += 1
            put(cur, k, value())
        skip()
        if i < n and s[i] not in "\r\n":
            raise ValueError("fin de ligne attendue")


def _toml_loads(text):
    """`tomllib` (3.11+) ou le lecteur de secours. Tout échec de lecture devient ValueError : un manifeste piégé
    (imbrication profonde → RecursionError, code point hors plage…) ne doit jamais interrompre l'analyse."""
    try:
        import tomllib
    except ImportError:         # Python 3.9 et 3.10
        tomllib = None
    try:
        return tomllib.loads(text) if tomllib else _toml_fallback(text)
    except Exception as e:      # RecursionError, OverflowError, TOMLDecodeError…
        raise ValueError(f"TOML illisible : {type(e).__name__}") from None


def manifest_deps(p, text):
    """Noms des dépendances déclarées (tables de dépendances seulement : jamais le nom, la description ou les
    mots-clés du projet). Renvoie (famille, ensemble de noms) ; ensemble vide si le fichier ne se lit pas."""
    n = p.name.lower()
    try:
        if n == "package.json":
            data = json.loads(text)
            return "npm", {k for key in NPM_DEP_KEYS if isinstance(data.get(key), dict) for k in data[key]}
        if n == "cargo.toml":
            data = _toml_loads(text)
            tables = [data.get("dependencies"), (data.get("workspace") or {}).get("dependencies")]
            names = set()
            for t in tables:
                if isinstance(t, dict):
                    for k, v in t.items():
                        names.add(k)
                        if isinstance(v, dict) and isinstance(v.get("package"), str):
                            names.add(v["package"])     # dépendance renommée
            return "cargo", names
        if n == "pyproject.toml":
            data = _toml_loads(text)
            proj = data.get("project") or {}
            specs = list(proj.get("dependencies") or [])
            for group in (proj.get("optional-dependencies") or {}).values():
                specs += list(group or [])
            names = {_py_name(s) for s in specs if isinstance(s, str)}
            poetry = ((data.get("tool") or {}).get("poetry") or {}).get("dependencies") or {}
            names |= {k.lower() for k in poetry}
            return "py", names - {None}
        if n.startswith("requirements") and n.endswith(".txt"):
            return "py", {_py_name(x) for x in text.splitlines()
                          if x.strip() and not x.lstrip().startswith(("#", "-"))} - {None}
    except (ValueError, ImportError, AttributeError, TypeError):
        pass
    return None, set()


def has_backend(root, walk):
    """Backend repéré : go.mod, une dépendance de framework serveur déclarée, ou une conf de serveur TLS.
    Les dossiers d'outils (`.claude/`, `.agents/`) ne comptent pas : une skill installée n'est pas le projet."""
    for p in walk(root):
        rel = p.relative_to(root).as_posix()
        if skipped(rel) or outside(root, p) or rel.split("/")[0] in (".claude", ".agents"):
            continue
        n = p.name.lower()
        if n == "go.mod":
            return True
        if n in ("cargo.toml", "package.json", "pyproject.toml") or (n.startswith("requirements")
                                                                    and n.endswith(".txt")):
            try:
                family, names = manifest_deps(p, p.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            if family and names & BACKEND_DEPS[family]:
                return True
        if p.suffix.lower() == ".conf" and is_tls_server(p.read_text(encoding="utf-8", errors="replace")):
            return True
    return False


# ------------------------------------------------------------------ liste d'exécution (agent, étape 6)

ITEMS = {
    "coffre-aead": (
        "Coffre ou données au repos : passer en AEAD symétrique versionné et migrer les données",
        ["Remplacer le chiffrement asymétrique classique par XChaCha20-Poly1305 (ou AES-256-GCM), clé de 256 bits",
         "Préfixer chaque enregistrement d'un octet de version (format v2)",
         "Garder la clé maîtresse hors de la base : enveloppe KMS / TPM / HSM (ou trousseau OS en local)",
         "Écrire la migration : lire l'ancien format, réécrire en v2, puis retirer la lecture de l'ancien format"],
        "un test chiffre puis déchiffre en v2, un test relit une donnée v1 et la réécrit en v2, et le scan ne "
        "signale plus `pq-asym-at-rest`",
        "restaurer les fichiers depuis `docs/security/migration-pq/sauvegarde/` et la sauvegarde des données"),
    "double-signature": (
        "Mises à jour : double signature Ed25519 + ML-DSA-65 (FIPS 204)",
        ["Générer une paire ML-DSA-65 (clé privée hors dépôt, dans le gestionnaire de secrets de la CI)",
         "Signer chaque artefact avec les deux clés",
         "Vérifier les deux signatures côté client : les deux exigées, refus si l'une manque",
         "Publier la clé publique ML-DSA à côté de la clé Ed25519 (dans le même fichier de vérification)"],
        "un test refuse un artefact signé seulement en Ed25519 et un artefact à signature ML-DSA altérée, et "
        "accepte un artefact doublement signé",
        "revenir à la vérification Ed25519 seule depuis la sauvegarde ; ne jamais publier sans signature"),
    "pki-courte": (
        "PKI privée : autorité sans P-256, durée courte et rotation automatique",
        ["Émettre la nouvelle autorité en ML-DSA si la pile le permet, sinon P-384 ou RSA-3072",
         "Durée de l'autorité : 365 jours au plus ; certificats de service ≤ 24 h, renouvelés automatiquement",
         "Écrire la procédure de rotation (dans ce fichier ou `docs/security/`), puis faire tourner l'autorité "
         "existante et sa chaîne",
         "Certificats publics : contrôler la chaîne servie (`openssl s_client -showcerts`) ; changer d'autorité "
         "si un maillon est en P-256 (Chrome : 15 mars 2027)"],
        "un test émet un certificat de service avec la nouvelle autorité, vérifie sa chaîne et sa durée ≤ 24 h",
        "garder l'ancienne autorité en confiance le temps de la rotation, puis la révoquer"),
    "p256-pairs": (
        "Clés passées de P-256 à P-384 : vérifier les pairs et refaire les clés déjà émises",
        ["Lister chaque pair qui vérifie ces signatures ou fait cet échange (clients, services externes)",
         "Refaire les clés déjà émises en P-384 et les distribuer",
         "Si un pair externe impose P-256 : revenir à la ligne d'origine (sauvegarde) et le noter dans "
         "`decisions.md`"],
        "les tests d'intégration avec chaque pair passent en P-384",
        "restaurer la ligne depuis `docs/security/migration-pq/sauvegarde/`"),
    "dependances": (
        "Dépendances introduites par la migration",
        ["Ajouter au projet ce qu'exigent les réécritures (ex. `aws-lc-rs` pour rustls, `ml-dsa`, "
         "`chacha20poly1305`) : version courante seulement",
         "Vérifier les failles : `cargo audit` / `npm audit` (ou `osv-scanner`)",
         "Noter chaque choix dans `.agents/memory/decisions.md`",
         "nginx et Node : OpenSSL ≥ 3.5 sur le serveur pour X25519MLKEM768 ; Go : version qui définit "
         "`tls.X25519MLKEM768` (à vérifier)"],
        "le projet compile, `cargo audit` / `npm audit` sans faille ouverte, et le choix est dans decisions.md",
        "restaurer `Cargo.toml` / `package.json` depuis la sauvegarde"),
    "argon2-rehash": (
        "Argon2 relevé à 64 Mio : refaire les anciens hachages",
        ["À chaque connexion réussie, si les paramètres du hachage stocké sont plus faibles, refaire le hachage",
         "Vérifier le temps de hachage sur le serveur cible (rester utilisable)"],
        "un test connecte un compte haché avec les anciens paramètres et vérifie que le hachage stocké est refait",
        "restaurer la ligne depuis la sauvegarde (les anciens hachages restent vérifiables)"),
    "journal-groupe": (
        "Journaliser le groupe d'échange de clés de chaque connexion",
        ["Serveur : écrire le groupe négocié dans le journal d'accès (ex. la variable de nginx qui donne le groupe négocié, à vérifier dans la doc de la version installée, ou "
         "l'information de connexion de rustls / Go / Node)",
         "Alerter si une connexion interne négocie un groupe sans MLKEM"],
        f"une connexion de test apparaît dans le journal avec {HYBRID}",
        "retirer le champ du format de journal"),
    "chaine-servie": (
        "Vérifier sur le déploiement le groupe négocié et la chaîne servie",
        [f"`openssl s_client -connect <hôte>:443 -groups {HYBRID}` : le groupe doit être négocié",
         "`openssl s_client -connect <hôte>:443 -showcerts` : aucun maillon de la chaîne en P-256",
         "Sans déploiement accessible : noter « non vérifié » avec la raison, jamais coché par défaut"],
        "sortie des deux commandes collée comme preuve",
        "sans objet (lecture seule)"),
    "rotation-secrets": (
        "Faire tourner tous les secrets qui ont circulé avant la migration",
        ["Lister les secrets (jetons, clés d'API, mots de passe de service) passés sur un lien sans échange hybride",
         "Les régénérer et révoquer les anciens (récolter maintenant, déchiffrer plus tard)",
         "Ne jamais écrire leur valeur : seulement le nom de la variable d'environnement"],
        "chaque ancien secret est refusé par le service, le nouveau accepté",
        "les anciens secrets ne reviennent jamais : en cas de panne, en émettre de nouveaux"),
    "verrouillage": (
        "Mode verrouillage",
        ["Sceller les clés, geler les déploiements, révoquer (jamais effacer) les sessions et jetons",
         "Seuils de déclenchement réglables ; déverrouillage par clé physique WebAuthn, voire deux personnes",
         "Aucune riposte contre l'attaquant (illégal, en Suisse comme ailleurs)"],
        "un test déclenche le verrouillage : les écritures sont refusées, rien n'est effacé, le déverrouillage "
        "exige la clé physique",
        "désactiver le déclencheur (le mode reste disponible)"),
    "leurres": (
        "Leurres (honeytokens) qui déclenchent l'alerte",
        ["Placer des faux identifiants / fausses clés / fausses lignes en base, jamais utilisés légitimement",
         "Toute utilisation déclenche une alerte (et, si réglé, le mode verrouillage)"],
        "un test utilise un leurre et vérifie l'alerte",
        "retirer les leurres"),
    "sauvegardes-hors-ligne": (
        "Sauvegardes chiffrées hors ligne",
        ["Sauvegarde chiffrée en AEAD symétrique 256 bits, clé hors de la machine sauvegardée",
         "Copie hors ligne (non joignable depuis le serveur) ; test de restauration régulier"],
        "une restauration complète réussie sur une machine vierge",
        "sans objet (ajout)"),
}
ITEMS.update({
    "rsa-pq": (
        "Clés RSA : 3072 bits en attendant, puis ML-DSA ou hybride",
        ["Refaire en 3072 bits au moins les clés RSA déjà émises, puis les distribuer (la réécriture ne touche "
         "que la génération : une clé existante n'est jamais modifiée)",
         "Passer en ML-DSA, ou en hybride (classique + ML-DSA), dès que la bibliothèque du projet le permet ; noter "
         "le choix dans `.agents/memory/decisions.md`",
         "Si un pair externe impose une autre taille : revenir à la ligne d'origine (sauvegarde) et le noter dans "
         "`decisions.md`"],
        "un test génère une clé et vérifie sa taille (3072 bits au moins), et les tests avec chaque pair passent",
        "restaurer la ligne depuis `docs/security/migration-pq/sauvegarde/`"),
    "rsa-chiffrement": (
        "Chiffrement RSA PKCS#1 v1.5 ou brut : le remplacer",
        ["Échange avec un pair : ML-KEM hybride (X25519MLKEM768) à la place du chiffrement RSA",
         "Même programme qui chiffre et déchiffre : AEAD symétrique 256 bits (XChaCha20-Poly1305 / AES-256-GCM), "
         "octet de version",
         "Migrer les données déjà chiffrées (déchiffrer avec l'ancienne clé, rechiffrer), puis retirer l'ancien "
         "code"],
        "un test chiffre puis déchiffre avec le nouveau format, un test relit une ancienne donnée et la réécrit, et "
        "le scan ne signale plus `pq-rsa-encrypt`",
        "restaurer le fichier depuis git ; garder l'ancienne clé le temps de migrer les données"),
    "jwt-pq": (
        "JWT émis par l'application : sortir de RS256 / ES256 / EdDSA",
        ["Premier choix : sessions serveur, ou jetons opaques aléatoires de 256 bits gardés côté serveur (déjà "
         "sûrs face au quantique)",
         "Sinon, en attendant : RS384 avec une clé de 3072 bits au moins, ou ES384",
         "Puis ML-DSA dès qu'un format JWT post-quantique est disponible dans la bibliothèque (noté dans "
         "`decisions.md`)",
         "Un JWT imposé par un tiers (ex. GitHub, RS256) n'est pas concerné : il reste « suivi »"],
        "un test émet un jeton avec le nouveau format et refuse un jeton RS256 / ES256 / EdDSA ; le scan ne "
        "signale plus `pq-jwt-classic`",
        "restaurer le fichier depuis git ; les jetons déjà émis expirent d'eux-mêmes (durée courte)"),
    "certificats-courts": (
        "Certificats courts : 90 jours au plus, renouvelés automatiquement",
        ["Renouvellement automatique (ACME ou tâche planifiée) bien avant la date de fin ; viser 47 jours",
         "Nouvelle clé à chaque renouvellement (rotation des clés)",
         "Alerte quand un certificat approche de sa date de fin"],
        "un test émet un certificat et vérifie sa durée (90 jours au plus) ; un renouvellement à blanc réussit",
        "restaurer la ligne depuis la sauvegarde (un certificat déjà émis reste valable jusqu'à sa date)"),
})
BACKEND_ITEMS = ("rotation-secrets", "verrouillage", "leurres", "sauvegardes-hors-ligne")
RULE_ITEM = {"pq-asym-at-rest": "coffre-aead", "pq-sign-classic": "double-signature", "pq-ca-p256": "pki-courte",
             "pq-long-ca": "pki-courte", "pq-rsa-weak": "rsa-pq", "pq-rsa-encrypt": "rsa-chiffrement",
             "pq-jwt-classic": "jwt-pq", "crypto-cert-long": "certificats-courts"}
ITEM_RE = re.compile(r"^- \[( |x|X)\] \*\*([a-z0-9][a-z0-9-]*)\*\*")


def wanted_items(rewrites, manual, tls_server, backend):
    ids = []

    def add(i):
        if i not in ids:
            ids.append(i)
    rewritten = {x for r in rewrites for x in r["rules"]}
    rules = rewritten | {m["rule"] for m in manual}
    for r in sorted(rules):
        if r in RULE_ITEM:
            add(RULE_ITEM[r])
    if "pq-p256" in rewritten:
        add("p256-pairs")
    if "argon2-low-memory" in rewritten:
        add("argon2-rehash")
    if "pq-tls-classic" in rewritten or rules & {"pq-asym-at-rest", "pq-sign-classic"}:
        add("dependances")
    if tls_server:
        add("journal-groupe")
        add("chaine-servie")
    if backend:
        for i in BACKEND_ITEMS:
            add(i)
    return ids


def render_item(iid):
    title, steps, test, back = ITEMS[iid]
    lines = [f"- [ ] **{iid}** — {title}"]
    lines += [f"  - Étape : {s}" for s in steps]
    lines += [f"  - Test d'acceptation : {test}", f"  - Retour arrière : {back}",
              "  - Preuve (commande de test et résultat) : à remplir par l'agent"]
    return "\n".join(lines)


def render_ambiguous(path, rule, entries):
    iid = "ambigu-" + re.sub(r"[^a-z0-9]+", "-", f"{rule}-{path}".lower()).strip("-")
    lines = [f"- [ ] **{iid}** — `{path}` : {RULE_INFO.get(rule, (rule,))[0]} (ligne ambiguë, non réécrite)"]
    for e in entries:
        lines.append(f"  - ligne {e['line']} : `{e['before'][:140]}`")
    lines += [f"  - Étape : appliquer à la main le correctif « {RULE_INFO[rule][3]} »" if rule in RULE_INFO else
              "  - Étape : appliquer le correctif de la règle",
              "  - Test d'acceptation : `security_check.py scan` ne signale plus ces lignes, et les tests du projet "
              "passent",
              "  - Retour arrière : restaurer le fichier depuis la sauvegarde ou git",
              "  - Preuve (commande de test et résultat) : à remplir par l'agent"]
    return iid, "\n".join(lines)


def parse_items(text):
    """Blocs existants de la liste d'exécution : id → (coché ?, texte du bloc)."""
    out, cur, buf = {}, None, []
    section = text.split("## Liste d'exécution", 1)
    if len(section) < 2:
        return out
    body = section[1].split("\n## ", 1)[0]
    for line in body.splitlines():
        m = ITEM_RE.match(line)
        if m:
            if cur:
                out[cur[0]] = (cur[1], "\n".join(buf).rstrip())
            cur, buf = (m.group(2), m.group(1).lower() == "x"), [line]
        elif cur and (line.startswith("  ") or not line.strip()):
            buf.append(line)
        elif cur:
            out[cur[0]] = (cur[1], "\n".join(buf).rstrip())
            cur, buf = None, []
    if cur:
        out[cur[0]] = (cur[1], "\n".join(buf).rstrip())
    return out


def _section(text, title):
    parts = text.split(f"## {title}\n", 1)
    if len(parts) < 2:
        return []
    return [x for x in parts[1].split("\n## ", 1)[0].splitlines() if x.strip()]


def render_report(old, date, version, opts, rewrites, manual, kept, ids, ambiguous, backend, extra=None):
    extra = extra or {}
    previous = parse_items(old)
    blocks, open_ids = [], []
    for iid in ids:
        if iid in previous:
            done, block = previous[iid]
        else:
            done, block = False, render_item(iid)
        blocks.append(block)
        if not done:
            open_ids.append(iid)
    for iid, block in ambiguous:
        if iid in previous:
            done, block = previous[iid]
        else:
            done = False
        blocks.append(block)
        if not done:
            open_ids.append(iid)
    # Éléments d'un passage précédent qui ne sont plus détectés : gardés tels quels (preuve conservée).
    for iid, (done, block) in previous.items():
        if iid not in ids and iid not in {a for a, _ in ambiguous}:
            blocks.append(block)
            if not done and not iid.startswith("ambigu-"):
                open_ids.append(iid)
    passes = [x for x in _section(old, "Passages") if x.startswith("- ")]
    summary = (f"{len(rewrites)} réécriture(s) appliquée(s)" if rewrites and not opts["dry_run"]
               else "rien à migrer (aucune réécriture restante)")
    passes.append(f"- {date} — {summary} ; {len(manual)} ligne(s) ambiguë(s) pour l'agent"
                  + (" ; TLS 1.2 gardé (`--compat-tls12`)" if opts["compat"] else ""))
    rows = [x for x in _section(old, "Réécritures appliquées") if x.startswith("| ") and not x.startswith("| Fichier")
            and not x.startswith("|---")]
    rows += [f"| `{r['path']}:{r['line']}` | {r['rule']} | `{_cell(r['before'])}` | `{_cell(r['after'])}` |"
             for r in rewrites]
    lines = [
        "# Migration post-quantique", "",
        f"<!-- kosmos:migration-pq date={date} {COMPAT_MARK if opts['compat'] else 'compat-tls12=non'} -->", "",
        f"Écrit par Kosmos {version}. La sécurisation est **appliquée par défaut** : les réécritures sûres sont "
        "faites, chaque fichier modifié est d'abord copié dans `docs/security/migration-pq/sauvegarde/`. Le reste "
        "est une **liste d'exécution** que l'agent fait tout de suite à l'étape 6 : implémenter, tester, cocher "
        "avec la preuve, journaliser. Un point impossible (pas de backend, code absent) est noté « sans objet » "
        "avec la raison. Rien ne reste « recommandé ».", "",
        "Guide : `references/post-quantique.md` de la skill Kosmos.", "",
        "## Passages", "", *passes, "",
        "## Réécritures appliquées", "",
        "| Fichier:ligne | Règle | Avant | Après |", "|---|---|---|---|", *(rows or ["| — | — | — | — |"]), "",
    ]
    if kept:
        lines += ["## Gardé par choix : TLS 1.2 (`--compat-tls12`)", "",
                  "TLS 1.2 reste permis à la demande de l'utilisateur ; sans échange post-quantique sur ces liens. "
                  "Relancer sans `--compat-tls12` pour passer en TLS 1.3 seul.", ""]
        lines += [f"- `{k['path']}:{k['line']}` : `{_cell(k['before'])}`" for k in kept] + [""]
    if extra.get("third"):
        lines += ["## Non migré (tiers)", "",
                  "Fichiers de tiers (`.claude/`, `.agents/`, dossiers vendus) : jamais réécrits, leurs empreintes ou leur "
                  "mise à jour en dépendent. Mettre à jour le composant à la source, ou le remplacer.", ""]
        lines += [f"- `{t['path']}:{t['line']}` [{t['rule']}] : non migré (tiers) — `{_cell(t['before'])}`"
                  for t in extra["third"]] + [""]
    if extra.get("links"):
        lines += ["## Ignoré : lien ou jonction", "",
                  "Fichiers atteints par un lien symbolique ou une jonction, ou hors de la cible : jamais écrits.", ""]
        lines += [f"- `{x}`" for x in extra["links"]] + [""]
    dated = [x for x in _section(old, "Retour arrière") if re.match(rf"- `{re.escape(BACKUP_DIR)}-\d{{8}}-\d", x)]
    dated += [f"- `{d}/` : état d'avant le passage du {date}" for d in extra.get("dated", [])]
    lines += ["## Retour arrière", "",
              f"- `{BACKUP_DIR}/<chemin>` : l'original, avant la toute première réécriture (jamais écrasé).",
              f"- `{BACKUP_DIR}-<horodatage>/<chemin>` : l'état juste avant chaque réécriture suivante d'un fichier "
              "déjà migré (les modifications faites entre deux passages ne sont pas perdues).",
              "- Restaurer : recopier le fichier voulu à son chemin d'origine, puis relancer les tests.", *dated, ""]
    lines += ["## Liste d'exécution", "", *(blocks or ["- rien à exécuter"]), ""]
    if not backend:
        lines += ["Aucun backend repéré par Kosmos : verrouillage, leurres, rotation des secrets et sauvegardes hors "
                  "ligne ne sont pas listés (à confirmer par l'agent ; à ajouter dès qu'un backend existe).", ""]
    lines += ["## Dépendances", "",
              "Kosmos n'ajoute ni ne télécharge aucune dépendance. Celles qu'exige la migration (ex. `aws-lc-rs`, "
              "`ml-dsa`, `chacha20poly1305`) sont ajoutées au projet par l'agent : vérifier la version courante et "
              "les failles (`cargo audit` / `npm audit`), puis noter le choix dans `.agents/memory/decisions.md`.", "",
              "## Hors de contrôle (suivi, non appliqué)", "",
              *[f"- `{w['path']}:{w['line']}` [{w['rule']}] : suivi, imposé par un tiers — `{_cell(w['before'])}`"
                for w in extra.get("watch", [])],
              "- JWT imposés par un tiers (ex. RS256 de GitHub).",
              "- Algorithmes des clés WebAuthn des utilisateurs.",
              "- Date à laquelle les autorités publiques émettront des certificats ML-DSA ou en arbre de Merkle (MTC) : "
              "dès que c'est disponible, `migrate-pq` l'applique au passage suivant (la règle `pq-ca-p256` reste "
              "active).", ""]
    return "\n".join(lines), open_ids


def _cell(s):
    return s.replace("|", "\\|").replace("`", "'")[:140]


NEXT_PREFIX = "- Migration post-quantique"


def update_etat(root, open_ids):
    etat = root / ".agents" / "memory" / "etat.md"
    if not etat.is_file():
        return False
    text = etat.read_text(encoding="utf-8")
    text = "\n".join(x for x in text.split("\n") if not x.startswith(NEXT_PREFIX))
    if open_ids:
        line = (f"{NEXT_PREFIX} : exécuter tout de suite la liste d'exécution de `{REPORT}` ({len(open_ids)} point(s) "
                "ouvert(s)) — implémenter, tester, cocher avec la preuve, journaliser")
        m = re.search(r"^## Prochaine étape[^\n]*\n", text, re.M)
        if m:
            text = text[:m.end()] + line + "\n" + text[m.end():]
        else:
            text = text.rstrip("\n") + f"\n\n## Prochaine étape exacte\n{line}\n"
    safe_write_text(root, etat, text)
    return True


def migrate(target, opts, walk, code_ext, guard, version):
    """Exécute la migration. Renvoie (code, résultat). `guard(root)` → vrai si la cible est un export brut."""
    root = Path(target).resolve()
    if not root.is_dir():
        return 1, {"error": f"Dossier introuvable : {root}"}
    export = guard(root)
    files, manual, kept, tls_server, third, links, watch = plan(root, walk, code_ext, opts["compat"])
    rewrites = []
    new_content = {}
    for rel, (p, lines, hits) in files.items():
        out, changes = apply_file(lines, hits)
        for idx, before, after, rules in changes:
            rewrites.append({"path": rel, "line": idx + 1, "rule": "+".join(rules), "rules": rules,
                             "before": before.strip(),
                             "after": after.strip()})
        if changes:
            new_content[rel] = (p, "".join(out))
    result = {"root": str(root), "rewrites": rewrites, "manual": manual, "kept": kept, "dry_run": opts["dry_run"],
              "compat_tls12": opts["compat"], "export": export, "third_party": third, "links": links,
              "watch": watch}
    if export and not opts["dry_run"]:
        result["message"] = ("export de design brut détecté : la source n'est jamais modifiée. Migrer dans la copie "
                             "rangée (étape 5 de Kosmos), puis relancer `migrate-pq` sur cette copie. Rien n'a été "
                             "écrit.")
        result["refused"] = True
        return 2, result
    if opts["dry_run"]:
        result["message"] = (f"aperçu : {len(rewrites)} réécriture(s) possible(s), rien n'a été écrit"
                             if rewrites else "rien à migrer (aperçu)")
        if export:
            result["message"] += " ; export de design brut : la migration se fera dans la copie rangée, jamais ici"
        result["open_items"] = None
        return 0, result
    backup = root / BACKUP_DIR
    report = root / REPORT
    etat = root / ".agents" / "memory" / "etat.md"
    bad = [d for d in (report, etat, backup) if unsafe_dest(root, d)]
    if bad:
        result["message"] = ("écriture refusée : " + ", ".join(d.relative_to(root).as_posix() for d in bad) +
                             " est un lien, une jonction ou passe par l'un d'eux. Rien n'a été écrit ; supprimer le "
                             "lien puis relancer.")
        result["refused"] = True
        return 2, result
    stamp = time.strftime("%Y%m%d-%H%M%S") + f"-{int(time.time() * 1000) % 1000:03d}"
    dated = []
    refused = set()
    for rel, (p, text) in new_content.items():
        dest = backup / rel
        if dest.exists() and not unsafe_dest(root, dest):  # original déjà gardé : sauvegarde datée de l'état actuel
            dest = root / f"{BACKUP_DIR}-{stamp}" / rel
        try:
            safe_backup(root, p, dest)
        except (UnsafeWrite, FileExistsError):
            # Sauvegarde impossible sans suivre un lien : le fichier n'est pas réécrit (jamais sans sauvegarde).
            refused.add(rel)
            links.append(f"{rel} (sauvegarde refusée : {dest.relative_to(root).as_posix()})")
            continue
        if dest.is_relative_to(root / f"{BACKUP_DIR}-{stamp}") and f"{BACKUP_DIR}-{stamp}" not in dated:
            dated.append(f"{BACKUP_DIR}-{stamp}")
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(text)
    if refused:
        rewrites[:] = [r for r in rewrites if r["path"] not in refused]
        new_content = {k: v for k, v in new_content.items() if k not in refused}
    backend = has_backend(root, walk) or tls_server
    ids = wanted_items(rewrites, manual, tls_server, backend)
    groups = {}
    for m in manual:
        groups.setdefault((m["path"], m["rule"]), []).append(m)
    ambiguous = [render_ambiguous(path, rule, entries) for (path, rule), entries in sorted(groups.items())]
    old = report.read_text(encoding="utf-8") if report.is_file() else ""
    date = time.strftime("%Y-%m-%d")
    text, open_ids = render_report(old, date, version, opts, rewrites, manual, kept, ids, ambiguous, backend,
                                   {"third": third, "links": links, "dated": dated, "watch": watch})
    safe_write_text(root, report, text)
    result["report"] = str(report)
    result["backup"] = str(backup) if new_content else None
    result["dated_backups"] = dated
    result["open_items"] = len(open_ids)
    result["open_ids"] = open_ids
    result["memory"] = update_etat(root, open_ids)
    result["message"] = (f"{len(rewrites)} réécriture(s) appliquée(s)" if rewrites
                         else "rien à migrer (aucune réécriture restante)") + \
        (f" ; {len(open_ids)} point(s) de la liste d'exécution à faire par l'agent" if open_ids else "")
    return 0, result


def print_result(code, res):
    if res.get("error"):
        print(res["error"])
        return
    head = "Aperçu (--dry-run)" if res["dry_run"] else "Migration post-quantique"
    print(f"{head} — {res['root']}")
    for r in res["rewrites"][:40]:
        print(f"  {r['path']}:{r['line']} [{r['rule']}]\n    avant : {r['before']}\n    après : {r['after']}")
    if len(res["rewrites"]) > 40:
        print(f"  … +{len(res['rewrites']) - 40}")
    for k in res["kept"][:10]:
        print(f"  gardé (--compat-tls12) : {k['path']}:{k['line']}  {k['before']}")
    for m in res["manual"][:20]:
        print(f"  pour l'agent : {m['path']}:{m['line']} [{m['rule']}]  {m['before'][:100]}")
    if len(res["manual"]) > 20:
        print(f"  … +{len(res['manual']) - 20}")
    print(("⚠ " if res.get("refused") else "→ ") + res["message"])
    if res.get("report"):
        print(f"→ {res['report']}" + (" (mémoire : etat.md)" if res.get("memory") else ""))


def as_json(res):
    return json.dumps(res, ensure_ascii=False, indent=2)
