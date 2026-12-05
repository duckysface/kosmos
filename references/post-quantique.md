# Sécurité post-quantique — appliquée par défaut

Kosmos ne se contente pas de signaler la cryptographie qui ne tiendra pas face au quantique : il la **migre tout de
suite**, dans le projet cible, sans attendre 2027. Le but : une appli sécurisée dès le départ.

Seule exception, la règle fondatrice de Kosmos : la **source d'un export de design brut n'est jamais modifiée**. Sur
un export, la migration se fait dans la copie rangée (étape 5), jamais dans l'original.

Kosmos (la skill) reste en Python standard, sans aucune dépendance : il détecte, réécrit les fichiers du projet cible
et donne à l'agent une liste d'exécution. Les bibliothèques nécessaires sont ajoutées **au projet** par l'agent.

## Pourquoi maintenant

- **« Récolter maintenant, déchiffrer plus tard »** : tout ce qui circule aujourd'hui avec un échange de clés classique
  peut être enregistré, puis lu plus tard par un ordinateur quantique. Les secrets d'aujourd'hui sont déjà exposés.
- Les dates se rapprochent (voir le calendrier) et la recherche s'accélère.

## Calendrier daté

| Date | Fait | Source |
|---|---|---|
| 2 décembre 2026 | Avis NSA / ONCD / CISA : passage **immédiat** au post-quantique ; inventaire des algorithmes ; courbes autres que P-384 / P-521, EdDSA, DSA et anciens groupes DH à recenser ; échange de clés hybride (X25519MLKEM768, RFC 10024) ; racines RSA-3072 ou P-384 en attendant ML-DSA ; OpenSSH ≥ 10.6 et clés `ssh-mldsa44-ed25519`. | words.filippo.io/nsa-advisory (lu le 2026-12-05) |
| début 2027 | Cloudflare : premiers **certificats en arbre de Merkle (MTC)** post-quantiques (brouillon IETF `draft-ietf-plants-merkle-tree-certs`). | blog.cloudflare.com/project-quantum-leap (lu le 2026-12-05) |
| 2027 | Cloudflare vise le **tout post-quantique en 2027** (et non 2029), en citant la recherche accélérée par l'IA. | blog.cloudflare.com/project-quantum-leap (lu le 2026-12-05) |
| 15 mars 2027 | Chrome prévoit de ne plus faire confiance aux clés d'autorité de certification **ECDSA P-256**. Conseil du billet : chaîner vers une autorité sans P-256 (idéalement conforme CNSA 1.0), migrer aussi les clés des serveurs ; échange hybride X25519MLKEM768 ; certificats en arbre de Merkle (MTC) pris en charge « très tôt l'an prochain ». Le billet ne dit pas si les autorités intermédiaires sont visées comme les racines. | blog.google/security/keeping-https-connections-safe-in-chrome (3 déc. 2026, lu le 2026-12-05) |

## RSA : ce que l'on sait (vérifié le 2026-12-05)

On ne sait pas quelle cryptographie classique est touchée. C'est pourquoi Kosmos traite **RSA comme les courbes** :
hybride post-quantique partout, et tailles d'attente relevées en attendant.

- **Aucune attaque publiée contre RSA**, ni aucune taille de clé RSA désignée, dans les sources lues : Cloudflare,
  « PQ is still safe » (1er déc.) et « Project Quantum Leap » (3 déc.) ; Filippo Valsorda, sur l'avis NSA (2 déc.).
- La déclaration commune ONCD / NSA / CISA (2 déc., citée par Cloudflare) dit que des découvertes signalées par des
  entreprises d'IA « touchent la sécurité de certaines cryptographies en usage », sans menace immédiate et
  généralisée, et sans préciser lesquelles. Cloudflare avance pour cette raison son passage au post-quantique de
  2029 à 2027 pour **tout ce qui dépend de RSA ou des courbes elliptiques**.
- Lecture de Filippo Valsorda (interprétation, non officielle) : les courbes de 256 bits (P-256, X25519, Ed25519)
  sont la cible probable ; RSA n'est pas nommé ; RSA-3072 et P-384 sont des solutions d'attente, RSA-2048 un
  dernier recours.
- Anthropic a publié le 30 nov. des résultats théoriques sur les réseaux euclidiens, qui touchent ML-KEM / ML-DSA.
  Cloudflare et les auteurs les disent **non pratiques** aux tailles déployées.
- Non vérifié : aucune déclaration publique de Matthew Prince (X) n'a été lue ; l'avis NSA lui-même n'a pas été lu.

Ce que Kosmos en tire : clés RSA générées relevées à 3072 bits (`pq-rsa-weak`), puis ML-DSA ou hybride dès que la
bibliothèque le permet ; plus de chiffrement RSA PKCS#1 v1.5 ni RSA brut (`pq-rsa-encrypt`) ; JWT émis par
l'application hors de RS256 / ES256 / EdDSA (`pq-jwt-classic`) ; une autorité RSA-2048 passe à 3072 comme une autorité
P-256 passe à P-384 (`pq-ca-p256`).

## Ce que Kosmos repère

Règles de `security_check.py scan` (statut `candidate`, une ligne de constat, correctif en français). Dans
`foundations`, chacune donne un **❌** tant qu'elle n'est pas migrée ; aucune tâche backend ne démarre avec un ❌
ouvert.

Identifiants ASVS 5.0.0 ; l'ancien entre parenthèses, ex. `V12.1.2 (4.0.3 : V9.1.2)` (table officielle de
correspondance du dépôt OWASP/ASVS, tag `v5.0.0`). L'ancien V6.2.2 a été éclaté en 5.0.0 : chaque règle cite la
partie qui la concerne.

| Règle | Repère | Correctif | CWE / ASVS 5.0.0 |
|---|---|---|---|
| `pq-tls-classic` | `rustls::crypto::ring`, feature `ring` de rustls dans `Cargo.toml`, nginx `ssl_ecdh_curve` / `ssl_conf_command Groups`, Go `CurvePreferences`, Node `ecdhCurve` sans MLKEM | échange hybride X25519MLKEM768 ; plus d'échange RSA, certificat RSA ≥ 3072 bits | CWE-327 / V12.1.2 (4.0.3 : V9.1.2) |
| `pq-tls12` | `TLSv1.2` dans `ssl_protocols`, `rustls::version::TLS12`, Go `MinVersion: tls.VersionTLS12`, Node `minVersion: 'TLSv1.2'`, Python `minimum_version = ssl.TLSVersion.TLSv1_2`, crate openssl `SslVersion::TLS1_2` | TLS 1.3 seul | CWE-327 / V12.1.1 (4.0.3 : V9.1.3) |
| `crypto-tls-old` | TLS 1.0 ou 1.1 : mêmes formes (`TLSv1`, `TLSv1.1`, `VersionTLS10/11`, `TLSv1_1`, `SslVersion::TLS1`, `ssl.PROTOCOL_TLSv1`…) | TLS 1.3 seul ; avec `--compat-tls12`, TLS 1.2 au plus bas, jamais 1.0 ni 1.1 | CWE-327 / V12.1.1 |
| `pq-asym-at-rest` | `age::x25519`, `x25519::Identity`, `crypto_box_seal`, `sealed_box`, `SealedBox`, Go `box.SealAnonymous` (sauf si le fichier contient déjà un AEAD) | AEAD symétrique versionné + enveloppe | CWE-327 / V11.3.2, V11.3.3 (4.0.3 : V6.2.2) |
| `pq-sign-classic` | minisign, Ed25519, `ed25519_dalek` à moins de 5 lignes de update / release / verify ; `"pubkey"` de l'updater dans `tauri.conf.json` (sauf si le fichier contient déjà ML-DSA) | double signature Ed25519 + ML-DSA-65 | CWE-327 / V11.6.1 (4.0.3 : V6.2.2) |
| `pq-ca-p256` | P-256, ou RSA généré sous 3072 bits, dans un fichier qui crée une autorité (`is_ca`, `IsCA`, `CA:TRUE`, `keyCertSign`, `ca.key`, `req … -x509`…) | P-384 / RSA-3072 (ML-DSA dès que possible) | CWE-326 / V11.6.1 (4.0.3 : V6.2.2) |
| `pq-p256` | P-256 hors autorité, sous une forme de code : `prime256v1`, `secp256r1`, chaîne `"P-256"`, `P256`, constantes `…_P256_…`, crate `p256` | P-384 | CWE-326 / V11.6.1 (4.0.3 : V6.2.2) |
| `pq-rsa-weak` | clé RSA **générée** sous 3072 bits : `-newkey rsa:2048`, `rsa_keygen_bits:`, `genrsa … 2048`, `RsaPrivateKey::new(…, 2048)`, Go `rsa.GenerateKey(…, 2048)`, `RSA.generate(2048)`, `key_size=2048`, Node `modulusLength: 2048`, .NET `KeySize = 2048`, `ssh-keygen -t rsa -b 2048` | 3072 bits, puis ML-DSA ou hybride (`genrsa` sans taille, ou taille sans appel de génération sur la ligne : agent) | CWE-326 / V11.2.3, V11.6.1 |
| `pq-rsa-encrypt` | `Pkcs1v15Encrypt`, Go `EncryptPKCS1v15`, `RSA/ECB/PKCS1Padding`, `RSA_PKCS1_PADDING` / `RSA_NO_PADDING` près d'un chiffrement, `padding.PKCS1v15()` sur une ligne qui chiffre, `Crypto.Cipher.PKCS1_v1_5` | ML-KEM hybride, ou AEAD si le même programme chiffre et déchiffre | CWE-780 / V11.3.1 |
| `pq-jwt-classic` | JWT **signé ici** en RS256, ES256 ou EdDSA : Rust `Header::new(Algorithm::…)`, PyJWT `jwt.encode(…, algorithm=…)`, Go `jwt.NewWithClaims(jwt.SigningMethod…)`, JS `algorithm:` / `alg:` dans l'appel qui signe (`jwt.sign(`, `new SignJWT(`…) ou juste avant lui (options à part) ; seul l'appel qui englobe la ligne compte (jamais le code qui vérifie) | sessions serveur ou jetons opaques de 256 bits ; sinon RS384 (≥ 3072 bits) ou ES384, puis ML-DSA | CWE-327 / V9.1.2, V11.6.1 |
| `pq-jwt-third` (`needs_validation`) | même signature, avec un fournisseur nommé dans l'appel ou ses arguments, commentaires exclus, mot entier (GitHub, Apple, Google, Firebase, Okta, Auth0, Azure, VAPID / Web Push…) ; nommé seulement dans un commentaire ou une ligne voisine : `pq-jwt-classic` avec « tiers possible » | rien à changer ici : « suivi », ⚠️ dans `foundations` | CWE-327 / V9.1.2 |
| `pq-long-ca` | autorité de 5 ans ou plus : `-days` ≥ 1825, `Duration::days(` ≥ 1825, Go `AddDate(` ≥ 5, « 10 ans » | 365 jours + rotation écrite | CWE-324 / V11.2.1 (4.0.3 : V6.2.2) |
| `crypto-cert-long` | certificat rcgen hors autorité : `not_after` à plus de 398 jours (`Duration::days(N)` ou `date_time_ymd(…)`) | 90 jours au plus (47 visés), renouvelé automatiquement ; jamais réécrit (agent) | CWE-324 / V11.1.1 |
| `argon2-low-memory` | Argon2 sous 64 Mio : `Params::new(m, …)`, `memoryCost: m`, `memory_cost=m` avec m < 65536 (valeur littérale), réglage par défaut de la crate argon2 (19 Mio) | m = 65536 | CWE-916 / V11.4.2 (4.0.3 : V2.4.1) |
| `pq-deploy` (`needs_validation`, une seule fois) | un serveur TLS est repéré (rustls, axum-server, pingora, nginx, `tls.Config`, `https.createServer`) | groupe négocié et chaîne servie à vérifier sur le déploiement | CWE-327 / V12.1.2 (4.0.3 : V9.1.2) |

Une mention de P-256 en prose (commentaire, message d'erreur) n'est pas un constat : seules les formes de code
comptent, pour qu'un commentaire ne bloque pas les fondations pour toujours.

## Migration automatique

```bash
kosmos security migrate-pq <cible>                 # écrit par défaut
kosmos security migrate-pq <cible> --dry-run       # aperçu seulement, rien n'est écrit
kosmos security migrate-pq <cible> --compat-tls12  # garde TLS 1.2 (choix explicite, noté dans le rapport)
# équivalent : python "$SKILL/scripts/security_check.py" migrate-pq <cible> [--json]
```

Ce que fait la commande, dans l'ordre :
1. refuse si la cible est un **export de design brut** (code 2, rien n'est écrit) : relancer sur la copie rangée ;
2. copie chaque fichier qu'elle va modifier dans `docs/security/migration-pq/sauvegarde/<chemin>` : c'est
   l'original, jamais écrasé. Si un fichier déjà migré est réécrit à un passage suivant, son état du moment part
   dans `docs/security/migration-pq/sauvegarde-<horodatage>/<chemin>` (les modifications faites entre deux
   passages ne sont pas perdues). Les deux sont listées dans la section « Retour arrière » du rapport ;
3. applique les réécritures sûres, ligne par ligne ;
4. écrit `docs/security/migration-pq.md` : passages, table avant → après, liste d'exécution pour l'agent ;
5. ajoute en tête de « Prochaine étape exacte » de `.agents/memory/etat.md` la ligne « Migration post-quantique :
   exécuter tout de suite la liste d'exécution… » (retirée quand tout est coché).

Un second passage donne « rien à migrer », sauf les points de la liste d'exécution encore ouverts. Les points déjà
cochés (avec leur preuve) sont gardés tels quels. Les sauvegardes ne sont jamais scannées.

### Réécritures appliquées

| Constat | Réécriture |
|---|---|
| nginx `ssl_ecdh_curve …` sans MLKEM | `ssl_ecdh_curve X25519MLKEM768:X25519;` |
| nginx `ssl_conf_command Groups …` sans MLKEM | `ssl_conf_command Groups X25519MLKEM768:X25519;` |
| nginx `ssl_protocols … TLSv1.2 …` | `ssl_protocols TLSv1.3;` (sauf `--compat-tls12`) |
| `rustls::crypto::ring::default_provider()` | `rustls::crypto::aws_lc_rs::default_provider()` |
| feature `ring` de rustls dans `Cargo.toml` (ligne `rustls = {…}` ou table `[dependencies.rustls]`) | `ring` retiré, `aws_lc_rs` + `prefer-post-quantum` ajoutés |
| `rustls::version::TLS12` dans une liste de versions | retiré (ou remplacé par `TLS13` s'il est seul) ; une ligne `use` est laissée à l'agent |
| Go `CurvePreferences: []tls.CurveID{…}` sans MLKEM, sur une ligne | `tls.X25519MLKEM768` ajouté en tête |
| Go `MinVersion: tls.VersionTLS10/11/12` | `tls.VersionTLS13` (sauf `--compat-tls12`) |
| Node `ecdhCurve: '…'` sans MLKEM | `'X25519MLKEM768:X25519'` |
| Node `minVersion: 'TLSv1.2'` (ou plus ancien) | `'TLSv1.3'` (sauf `--compat-tls12`) |
| `PKCS_ECDSA_P256_SHA256`, `ECDSA_P256_SHA256_…_SIGNING`, `ECDH_P256` | équivalent P-384 (`…_P384_SHA384…`, `ECDH_P384`) ; les constantes de **vérification** (`…_ASN1`, `…_FIXED`) vérifient la signature d'un pair : laissées à l'agent |
| Go `elliptic.P256()` / `ecdh.P256()`, Python `ec.SECP256R1()`, Node `createECDH('prime256v1')` | P-384 |
| `namedCurve: 'P-256'` (ou `prime256v1`) | `'P-384'` (ou `secp384r1`) |
| openssl `-name prime256v1` / `ec_paramgen_curve:P-256` | `secp384r1` / `P-384` |
| `-days N` (N ≥ 1825), `Duration::days(N)`, Go `AddDate(N, …)` (N ≥ 5) pour une CA | `365` jours (`AddDate(1, …)`) + commentaire qui renvoie à la rotation (au-dessus de la commande si elle continue sur plusieurs lignes) |
| Argon2 `argon2::Params::new(m, …)` (ou `Params::new` quand le fichier importe celui d'argon2 et d'aucune autre crate) / `memoryCost: m` / `memory_cost=m`, m < 65536 ; toutes les occurrences de la ligne | m = 65536 ; jamais `scrypt::Params` ni une autre crate |
| Réglage par défaut d'Argon2 (`Argon2::default()`, 19 Mio) sur une ligne qui hache un mot de passe (`.hash_password(`), hors dérivation de clé | `Argon2::new(Argon2id, V0x13, Params::new(65536, 2, 1, None)…)` ; sinon ligne pour l'agent |
| RSA généré sous 3072 bits (formes de `pq-rsa-weak`), aussi pour une autorité | 3072, seulement quand la génération est certaine sur la ligne (`genrsa` : dernier argument de sa propre commande, jusqu'à `&&`, `;`, `|` ou `>` ; `key_size` / `modulusLength` / `KeySize` : appel de génération sur la même ligne, jamais une signature de fonction) ; jamais une taille lue ou contrôlée, jamais dans un fichier lié à un protocole tiers (JWT, WebAuthn… : agent) |
| TLS 1.0 / 1.1 (`ssl_protocols`, Go, Node, Python `minimum_version`, crate openssl `set_min_proto_version`) | TLS 1.3 ; avec `--compat-tls12`, TLS 1.2 (gardé et noté) ; jamais si un maximum sous 1.3 est fixé dans le fichier (agent : régler les deux ensemble) |

En `.bat` / `.cmd`, le commentaire de rotation est toujours écrit sur sa propre ligne (`REM` au-dessus de la
commande) : en fin de ligne, il serait passé en argument à openssl. Un BOM UTF-8 en tête de fichier est gardé.

Jamais réécrit par expression régulière, envoyé à l'agent (le constat reste ❌ tant qu'il n'est pas traité) :
- une ligne ambiguë (P-256 hors appel reconnu, nom de courbe dans une variable, directive sur plusieurs lignes,
  ligne `use`), un fichier illisible en UTF-8 ou de plus de 1 Mo ;
- **toute ligne P-256 d'un fichier qui parle d'un protocole qui impose P-256** : JWT / ES256, JOSE, COSE, WebAuthn,
  passkeys, FIDO, Web Push / VAPID, APNs, FCM. Ces protocoles sont hors de contrôle : les passer en P-384
  casserait les connexions ou les notifications ;
- **Argon2 utilisé comme dérivation de clé** (le fichier chiffre ou dérive une clé : `hash_password_into`,
  `derive_key`, `encrypt`, AEAD…) : changer la mémoire changerait la clé et rendrait les données illisibles ; l'agent
  migre les données (déchiffrer avec l'ancienne clé, rechiffrer avec la nouvelle).

Jamais touché :
- les fichiers de tiers : `.claude/` (skills épinglées : leurs empreintes seraient cassées), `.agents/`, dossiers
  `vendor/`, `third_party/`, `node_modules/`… ; listés dans le rapport « non migré (tiers) », ⚠️ dans
  `foundations` : mettre à jour le composant à la source ou le remplacer ;
- un fichier atteint par un lien symbolique ou une jonction Windows, ou situé hors de la cible : rien n'est écrit
  hors du projet (section « Ignoré : lien ou jonction »).

### Liste d'exécution (agent, étape 6)

Les migrations non mécaniques ne restent pas « recommandées » : l'agent les **fait dans la foulée**. Pour chacune,
`docs/security/migration-pq.md` donne les fichiers, les étapes, le test d'acceptation et le retour arrière.
L'agent implémente, teste, coche la ligne avec la preuve (commande de test et résultat) et journalise. Un point
impossible (pas de backend, code absent) est noté « sans objet » avec la raison.

| Point | Quand |
|---|---|
| `coffre-aead` : coffre en AEAD symétrique versionné, données migrées | `pq-asym-at-rest` |
| `double-signature` : Ed25519 + ML-DSA-65, les deux exigées | `pq-sign-classic` |
| `pki-courte` : PKI privée sans P-256, courte, rotation automatique ; chaîne publique contrôlée | `pq-ca-p256`, `pq-long-ca` |
| `p256-pairs` : pairs compatibles P-384, clés déjà émises refaites | P-256 réécrit hors autorité |
| `argon2-rehash` : anciens hachages refaits à la connexion | Argon2 relevé |
| `dependances` : bibliothèques ajoutées au projet, version courante, `cargo audit` / `npm audit`, choix dans `decisions.md` | toute migration qui en demande |
| `journal-groupe`, `chaine-servie` : groupe d'échange journalisé ; groupe et chaîne vérifiés sur le déploiement (sinon « non vérifié ») | serveur TLS repéré |
| `rotation-secrets`, `verrouillage`, `leurres`, `sauvegardes-hors-ligne` | dès qu'il y a un backend |
| `rsa-pq` : clés RSA déjà émises refaites en 3072 bits, puis ML-DSA ou hybride | `pq-rsa-weak` |
| `rsa-chiffrement` : ML-KEM hybride ou AEAD, données migrées | `pq-rsa-encrypt` |
| `jwt-pq` : sessions serveur ou jetons opaques, sinon RS384 / ES384, puis ML-DSA | `pq-jwt-classic` |
| `certificats-courts` : 90 jours au plus, renouvellement automatique, rotation des clés | `crypto-cert-long` |
| `ambigu-…` : une ligne par fichier et par règle, à corriger à la main | ligne ambiguë |

## Quoi changer, par stack

| Stack | À faire |
|---|---|
| Rust / rustls | rustls 0.23 avec le fournisseur `aws-lc-rs` et la feature `prefer-post-quantum` ; `rustls::crypto::aws_lc_rs::default_provider()` ; versions limitées à `TLS13` ; liens internes : seulement X25519MLKEM768. |
| Go | `tls.X25519MLKEM768` en tête de `CurvePreferences` (version de Go qui définit cette constante, à vérifier) ; `MinVersion: tls.VersionTLS13`. |
| Node | `ecdhCurve: 'X25519MLKEM768:X25519'` et `minVersion: 'TLSv1.3'` ; Node lié à OpenSSL ≥ 3.5. |
| nginx / OpenSSL | OpenSSL ≥ 3.5 ; `ssl_ecdh_curve X25519MLKEM768:X25519;` ; `ssl_protocols TLSv1.3;`. |
| SSH | OpenSSH ≥ 10.6 ; échange `mlkem768x25519-sha256` ; clés `ssh-mldsa44-ed25519`. |
| Tauri updater | garder la signature Ed25519 de l'updater **et** ajouter une signature ML-DSA-65 vérifiée par l'appli ; les deux exigées. |
| PKI privée | ML-DSA dès que la pile le permet, sinon P-384 ou RSA-3072 ; autorité ≤ 365 jours, certificats de service ≤ 24 h. |

## Nouvelles failles à connaître

- **Attaques par mesure de temps** : « KyberSlash » (2024) a touché des implémentations de Kyber qui n'étaient pas en
  temps constant. N'utiliser que des bibliothèques post-quantiques éprouvées, en temps constant, à jour, et
  toujours en **hybride** avec le classique (si l'un tombe, l'autre tient).
- **Agilité** : un format chiffré ou signé sans numéro de version empêche de changer d'algorithme. Tout format porte
  une version.
- **Secrets déjà exposés** : la migration protège ce qui circulera ; ce qui a circulé avant doit tourner.

## Défense active, sans riposte

Dès qu'il y a un backend : mode verrouillage (sceller les clés, geler les déploiements, révoquer — jamais effacer —
avec des seuils réglables et un déverrouillage par clé physique WebAuthn, voire à deux personnes), leurres
(honeytokens) qui déclenchent l'alerte, sessions courtes et nouvelle vérification avant toute action sensible,
sauvegardes chiffrées hors ligne.

**Limite écrite : aucune riposte contre l'attaquant** (illégal, en Suisse comme ailleurs). On détecte, on verrouille,
on révoque, on alerte.

## Hors de contrôle (suivi, non appliqué)

- JWT imposés par un tiers (ex. RS256 de GitHub) : chaque ligne repérée (`pq-jwt-third`) est listée avec son
  fichier dans la section « Hors de contrôle » de `docs/security/migration-pq.md`, et ⚠️ dans `foundations`.
- Algorithmes des clés WebAuthn des utilisateurs.
- Date à laquelle les autorités publiques émettront ML-DSA ou MTC : dès que c'est disponible, `migrate-pq`
  l'applique au passage suivant (la règle `pq-ca-p256` reste active).

## Limites de la détection

- Une valeur qui ne se lit pas sur la ligne (constante définie ailleurs, configuration chargée à l'exécution) n'est
  pas mesurée : Argon2 réglé par une constante, groupe TLS lu dans un fichier d'environnement… L'agent vérifie.
- rustls : le constructeur par défaut accepte TLS 1.2 ; la règle ne voit que `TLS12` écrit en toutes lettres.
  L'agent vérifie que la configuration se limite à TLS 1.3.
- Le groupe réellement négocié et la chaîne servie ne se voient que sur le déploiement (`pq-deploy`).

## Ce qui n'a pas pu être vérifié

- Le billet de Chrome ne précise pas si les autorités **intermédiaires** en P-256 sont visées comme les racines :
  vérifier toute la chaîne (`openssl s_client -showcerts`), pas seulement la racine.
- Aucune déclaration publique de Matthew Prince (X) sur RSA n'a été lue ; l'avis NSA lui-même n'a pas été lu (connu
  par Cloudflare et Filippo Valsorda).
- La liste complète des exigences CNSA 1.0 n'a pas été lue : seules les clés P-384 et RSA-3072, citées par les
  sources, sont reprises ici.

## Sources

- Cloudflare, « Project Quantum Leap » : https://blog.cloudflare.com/project-quantum-leap — lu le 2026-12-05.
- Filippo Valsorda, sur l'avis NSA / ONCD / CISA du 2 décembre 2026 : https://words.filippo.io/nsa-advisory — lu le
  2026-12-05.
- Cloudflare, « PQ is still safe » : https://blog.cloudflare.com/pq-is-still-safe — lu le 2026-12-05.
- Chrome, « Keeping HTTPS connections safe in Chrome » (3 déc. 2026) :
  https://blog.google/security/keeping-https-connections-safe-in-chrome/ — lu le 2026-12-05.
