# Stacks par intention

Source de vérité des choix techniques. `scripts/detect_project.py scan` propose une intention ; l'utilisateur confirme. **Tout ce que Kosmos fait construire est en Rust par défaut** : web, exécutables, mobile, backend, outils en ligne de commande. Kosmos lui-même reste en Python standard (ses scripts d'audit ne sont pas réécrits) ; ce sont les projets qu'il prépare qui sont en Rust.

Aucune version n'est écrite ici : pour chaque dépendance, noter « version courante vérifiée à l'installation + `cargo audit` » dans `.agents/memory/decisions.md`.

Résumé :

| Intention | Par défaut (Rust) | Repli justifié seulement si… |
|---|---|---|
| Site vitrine | Leptos (SSR, rendu statique possible) ou Zola pour un site purement statique | — |
| Dashboard | Leptos plein-stack (SSR + hydratation) sur Axum + SQLx + PostgreSQL | écrans JS déjà faits à garder (voir plus bas) |
| Backend | Axum + Tower + SQLx + PostgreSQL | — |
| Desktop (exe) | Tauri 2 avec une interface Leptos (ou Dioxus desktop) | — |
| iOS / Android | Dioxus mobile ou Tauri 2 mobile (interface Leptos), cœur Rust | une API native est imposée : SwiftUI / Compose avec cœur Rust via UniFFI |
| Outil en ligne de commande | Rust (clap) | — |

## Pourquoi Rust

Des faits, sans chiffres de performance : Kosmos ne mesure rien là-dessus, rien n'est donc annoncé.

- **Mémoire** : pas de ramasse-miettes ni de machine virtuelle à embarquer ; l'usage mémoire dépend de ce que le code alloue, pas d'un environnement d'exécution.
- **Processeur** : code compilé vers du natif ; pas de coût d'interprétation. Le gain réel d'un projet donné reste à mesurer sur ce projet (« non vérifié » tant que ce n'est pas fait).
- **Sûreté mémoire** : le compilateur refuse les accès invalides, les dépassements de tampon et les courses de données dans le code sûr (`unsafe` à relire à part). Ce sont des familles entières de failles que l'audit n'a plus à chercher.
- **Binaire unique** : un exécutable à déployer (serveur, desktop, outil en ligne de commande), sans Node ni Python à installer sur la machine cible.

## Équivalents de sécurité côté Rust

Les tâches de sécurité post-quantique (`post-quantique.md`) et de compagnes s'appuient sur ces crates, ajoutées **au projet** par l'agent (version courante vérifiée à l'installation + `cargo audit`) :

| Besoin | Crate Rust |
|---|---|
| TLS | `rustls` avec le fournisseur `aws-lc-rs` (échange hybride, détail et calendrier dans `post-quantique.md`) |
| Mots de passe | `argon2` (Argon2id) |
| Chiffrement authentifié | `chacha20poly1305` |
| Signatures post-quantiques | `ml-dsa` |

## Écrans déjà faits

Règle de Kosmos : on ne redessine pas. Sur un projet qui a déjà des écrans React, Svelte, Vue, Next, Nuxt ou Astro (détectés dans `package.json`), Kosmos les **garde tels quels** et tout le reste passe en Rust (backend, cœur, desktop). Il propose ensuite, comme **tâche du plan**, de porter ces écrans vers des composants Leptos, à l'identique ; jamais de conversion automatique. Sur un projet neuf (parcours Créer), tout est en Rust dès le départ. De simples maquettes HTML ne sont pas des écrans à garder : elles sont portées en Leptos.

## Cible de tokens Rust

`design build <tokens.json> --out <dossier> --targets rust` écrit `theme.rs` : une constante `pub const` par couleur de rôle (`Rgba`, octets 0-255), taille, espace, rayon, seuil d'écran (`f32`, pixels) et durée (`u32`, millisecondes), en `SCREAMING_SNAKE_CASE`. Utilisable par Leptos, Dioxus, egui ou Slint. Les composants Leptos lisent les variables CSS de `tokens/*.css` ; `theme.rs` sert aux interfaces natives et aux calculs.

---

## Site vitrine

- **Frontend** : Leptos (SSR, rendu statique possible) ; Zola si le site est purement statique (Markdown + gabarits, aucun JS par défaut). Interactivité par hydratation Leptos seulement là où elle sert.
- **Animations** : CSS (transitions, `@keyframes`, View Transitions API) ; respecter `prefers-reduced-motion`.
- **Style** : variables CSS de `tokens/*.css` (générées depuis les tokens du design system) ; Tailwind facultatif.
- **Dynamique léger** (formulaire de contact, newsletter) : **pas de backend dédié** pour ça seul : service de formulaires (Formspree, Web3Forms) ou fonction serverless écrite en Rust, avec validation côté serveur et anti-spam. Axum seulement si base de données, comptes ou vraie logique serveur ; blog : contenu statique (Zola) ou CMS headless.
- **Sécurité** : CSP stricte (pas de `unsafe-inline`, nonces/hashes), HTTPS forcé + HSTS, cookies `SameSite`, validation serveur de tout formulaire, jamais de HTML non échappé (pas d'`inner_html` sur du contenu utilisateur), anti-spam (rate limit + honeypot).

```
site/
  src/                # pages et composants Leptos (ou content/ + templates/ pour Zola)
  style/              # tokens.css, global.css
  public/             # favicon, robots.txt, images optimisées
  Cargo.toml
```

## Dashboard (connexion admin + utilisateur)

- **Frontend** : Leptos plein-stack (SSR + hydratation) ; fonctions serveur Leptos pour les appels au backend ; graphiques en SVG généré côté Leptos ou bibliothèque JS isolée si un graphique l'impose.
- **Backend** : Axum + Tower, SQLx + PostgreSQL (migrations versionnées).
- **Auth** : hash Argon2id ; sessions par cookie `HttpOnly; Secure; SameSite=Strict` ; MFA TOTP ; rôles admin/utilisateur vérifiés **côté serveur** sur chaque route (jamais seulement en masquant l'UI).
- **Protection** : rate limiting (tower-governor), verrouillage progressif du compte, jeton CSRF sur toute requête d'écriture, en-têtes de sécurité (CSP, HSTS, X-Content-Type-Options, frame-ancestors), journal d'audit (connexions, actions admin).
- **Écrans JS déjà faits** : gardés (voir « Écrans déjà faits ») avec le backend Axum ; le portage vers Leptos est une tâche du plan.
- **Alternative managée** : Supabase (Auth + Postgres + Row Level Security activé sur **toutes** les tables exposées).

```
web/                  # Leptos : src/pages/login.rs, src/pages/..., src/components/
  style/              # tokens.css
api/                  # Axum
  src/routes/ src/auth/ src/db/ src/middleware/
  migrations/
```

## Desktop

- **Tauri 2** : backend Rust, interface Leptos (ou Dioxus desktop). Electron seulement si une dépendance Node l'impose (plus lourd, surface d'attaque plus grande).
- **Stockage** : SQLite via rusqlite ou sqlx ; secrets dans le trousseau OS (crate `keyring`), jamais en clair dans un fichier.
- **Sécurité** : capabilities/permissions IPC minimales (allowlist par commande), CSP activée (`csp` non nul dans `tauri.conf.json`), pas de Node dans le renderer, plugin updater avec signature, signature de code obligatoire (Windows + macOS notarisation).

```
app/
  src/                # interface Leptos (écrans du design)
  src-tauri/src/      # commandes Rust (#[tauri::command])
  src-tauri/capabilities/
  src-tauri/tauri.conf.json
```

## iOS / Android

- **Par défaut** : Dioxus mobile ou Tauri 2 mobile (interface Leptos), avec un cœur Rust partagé avec le backend et le desktop.
- **Repli justifié seulement si une API native est imposée** : SwiftUI (iOS / macOS) ou Jetpack Compose (Android), avec le cœur Rust exposé via UniFFI. Écrire la raison dans `decisions.md`.
- **Stockage** : SQLite côté cœur Rust ; secrets dans le Keychain (iOS) ou Android Keystore, via le plugin ou la crate adaptée.
- **Sécurité iOS** : App Transport Security (pas de `NSAllowsArbitraryLoads`), LocalAuthentication (Face ID / Touch ID), certificate pinning pour l'API.
- **Sécurité Android** : R8/ProGuard, Network Security Config, certificate pinning, `usesCleartextTraffic="false"`, `debuggable` et `allowBackup` désactivés en release, BiometricPrompt.

```
core/                 # crate Rust (logique partagée ; UniFFI seulement pour le repli natif)
app/                  # Dioxus mobile ou Tauri 2 mobile
ios/ android/         # seulement pour le repli natif (Xcode SwiftUI / Gradle Compose)
```

## Outil en ligne de commande

- **Rust avec clap** (dérivation `Parser`), erreurs lisibles en français, code de sortie non nul en cas d'échec, sortie JSON optionnelle pour les scripts.
- Un test d'intégration par commande ; binaire unique à distribuer.

## Backend commun

- **Axum + Tower** (ou Actix-web), PostgreSQL + SQLx, Redis/Valkey (sessions, rate limit, cache).
- **Auth** : JWT court (15 min) + refresh token en cookie `HttpOnly` (rotation à chaque usage), ou sessions serveur ; Argon2id.
- **Protection** : rate limiting par IP **et** par compte, validation des entrées (crate `validator`), CSRF, en-têtes de sécurité, secrets en variables d'environnement (`.env.example` sans valeurs), journalisation des accès sensibles (sans données personnelles ni secrets).

## Menaces → protections

| Menace | Protection |
|---|---|
| Injection SQL | Requêtes paramétrées SQLx (`query!` / `bind`), jamais de `format!` |
| XSS | Échappement automatique du framework + CSP stricte |
| CSRF | Cookies `SameSite` + jetons CSRF |
| Brute force | Rate limiting, verrouillage progressif, MFA |
| Vol de session | Cookies `HttpOnly` + `Secure`, rotation de session au login |
| Fuite de données | TLS partout, chiffrement au repos, secrets hors du code |
| Dépendances vulnérables | `cargo audit`, `npm audit`, Dependabot |
