# 7. Rapport de conformité ISO/IEC 25010

Pour chacune des 8 caractéristiques du modèle de qualité du produit : l'exigence retenue, la manière de la vérifier, la **preuve concrète** (rapport, journal, capture, métrique) et le résultat avant / après.

Toutes les valeurs proviennent d'exécutions réelles du 24/11/2026, sur macOS 15 (Darwin 24.6), Python 3.13.1 :
- v1.0 : version volontairement vulnérable ;
- v2.0 : version corrigée.

Campagnes : `python -m scripts.campagne --phase avant|apres`.

## Synthèse

| # | Caractéristique | Exigence (critère de sortie) | Avant (v1.0) | Après (v2.0) | Verdict v2.0 |
|---|---|---|---|---|---|
| 6.1 | Aptitude fonctionnelle | 100 % des tests fonctionnels réussis | 133/133 · E2E 22/22 · Newman **32/34** | 140/140 · E2E 22/22 · Newman 38/38 | ✅ |
| 6.2 | Efficacité de performance | p95 < 500 ms, 20 utilisateurs, 0 erreur | p95 max 240 ms · 94 requêtes SQL par page | p95 max **61 ms** · 4 requêtes SQL par page | ✅ |
| 6.3 | Compatibilité | ≥ 2 navigateurs + API tierce | 3 navigateurs ✅ · panne de l'API masquée ❌ | 3 navigateurs ✅ · API tierce maîtrisée ✅ | ✅ |
| 6.4 | Facilité d'utilisation | 0 violation axe grave ; parcours E2E ; mobile | 0 violation ✅ | 0 violation ✅ | ✅ |
| 6.5 | Fiabilité | Aucune incohérence en cas de panne ou de concurrence | **6/10** | **12/12** | ✅ |
| 6.6 | Sécurité | 0 alerte High (SAST, DAST), 0 CVE, contrôles conformes | 8 alertes Bandit · 37 CVE · ZAP 5 High · D 0/12 · S 0/20 | 0 · 0 · ZAP 0 High · D 12/12 · S 23/23 | ✅ |
| 6.7 | Maintenabilité | Couverture ≥ 85 %, complexité ≤ 10, 0 alerte Ruff | 91,5 % · max 9 · **35 alertes** | 90,4 % · max 9 · 0 alerte | ✅ |
| 6.8 | Portabilité | Installation reproductible : autre OS, autre version de Python, autre SGBD | non conteneurisée | Docker Compose + PostgreSQL 17 (Linux) ✅ · 175 tests sous Linux / Python 3.11 ✅ | ✅ |

---

## 6.1 Aptitude fonctionnelle (complétude, exactitude, pertinence)

**Exigence.** Toutes les fonctionnalités du §4 sont implémentées et exactes (document 01, §1.1). Les 9 règles métier sont respectées (document 02).

**Vérification.**
- Tests unitaires en boîte noire : partitions, valeurs limites, automates.
- Tests d'intégration API ↔ base.
- Tests de contrat d'API (Newman).
- Parcours E2E (Playwright).

**Preuves.** `reports/apres/tests/unitaires_integration.html` (140 tests), `reports/apres/api/newman.html` (23 requêtes, 38 assertions), `reports/apres/e2e/tests_e2e.html` et captures `*_e03a_demande_adherent.png`, `*_e03b_validation_retour_bibliothecaire.png`.

**Avant / après.** En v1.0, Newman a mis au jour un vrai défaut d'exactitude (DR4) : supprimer un livre déjà prêté provoquait une erreur 500. En v2.0, l'historique est conservé et la réponse est 409.

## 6.2 Efficacité de performance (comportement temporel, utilisation des ressources)

**Exigence.** Temps de réponse p95 < 500 ms sur chaque requête de consultation, avec 20 utilisateurs simultanés pendant 60 s, sur une base de 10 000 livres et 20 000 exemplaires. 0 % d'erreur.

**Vérification.** Locust (`tests/perf/locustfile.py`) : 18 adhérents et 2 bibliothécaires. Comptage des requêtes SQL par recherche (`scripts/compter_requetes.py`).

**Preuves.** `reports/*/perf/locust.html`, `locust_stats.csv`, `requetes_sql.txt`.

| Requête | p95 avant | p95 après | Médiane avant → après |
|---|---|---|---|
| `GET /api/livres?q=` (recherche) | 230 ms | **58 ms** | 83 → 16 ms |
| `GET /catalogue?q=` (page HTML) | 240 ms | **61 ms** | 84 → 17 ms |
| `GET /api/livres?categorie_id=` | 140 ms | **12 ms** | 69 → 8 ms |
| `GET /api/livres/{id}` | 14 ms | 8 ms | 6 → 5 ms |
| `GET /api/tableau-de-bord` | 28 ms | 16 ms | 12 → 11 ms |
| `GET /api/prets` | 23 ms | 12 ms | 5 → 5 ms |
| Requêtes SQL pour une page de 20 livres | **94** | **4** | – |
| Erreurs | 0 / 1 015 | 0 / 1 116 | – |
| `POST /api/auth/connexion` (exclue de l'exigence) | 180 ms | 370 ms | 21 → 320 ms |

**Analyse.**
- La v1.0 respectait déjà l'exigence. La correction Q01 (suppression des requêtes N+1 et index) divise pourtant le p95 de la recherche par environ 4.
- La connexion devient plus lente : c'est un **compromis voulu** entre sécurité et performance (PBKDF2, 600 000 itérations, recommandation OWASP), qui rend la force brute hors ligne coûteuse. Elle n'a lieu qu'une fois par session.
- Le débit plafonne vers 19 req/s, mais c'est le profil de charge qui le fixe (pauses de 0,5 à 2 s entre les actions des utilisateurs), pas le serveur.

## 6.3 Compatibilité (coexistence, interopérabilité)

**Exigence.**
- Fonctionnement sur au moins 2 navigateurs.
- Coexistence avec un système tiers : l'API REST d'Open Library, utilisée pour pré-remplir une fiche à partir de l'ISBN.

**Vérification.**
- Les parcours E01 à E06 sont rejoués sur **Chromium, Firefox et WebKit** (le moteur de Safari).
- Tests S14 et F04 : appel au service tiers et comportement en cas de panne.
- Contrat JSON de l'API vérifié par Newman, pour l'interopérabilité avec d'autres clients.

**Preuves.** `reports/apres/e2e/` : 18 captures (`chromium_*`, `firefox_*`, `webkit_*`) et `tests_e2e.xml`. `reports/apres/fiabilite/tests_fiabilite.html` (F04).

**Avant / après.**
- En v1.0, une panne d'Open Library était avalée (`except: pass`) et transformée en un 404 trompeur, sans délai maximum (blocage possible) et sans vérification TLS.
- En v2.0, le délai est de 5 s, le TLS est vérifié et la réponse 503 est explicite. L'application reste disponible pendant la panne (`/sante` répond 200 dans F04).

## 6.4 Facilité d'utilisation (opérabilité, protection contre les erreurs, accessibilité)

**Exigence.**
- Parcours utilisateurs validés.
- Accessibilité de base WCAG 2.1 A/AA : 0 violation « serious » ou « critical ».
- Affichage mobile sans défilement horizontal.

**Vérification.**
- axe-core, injecté par Playwright, sur 4 pages : connexion, catalogue, résultats de recherche, fiche livre.
- E06 : fenêtre de 390 × 844 px.
- E01 : message d'erreur clair en cas d'échec de connexion.

**Preuves.** `reports/apres/e2e/axe_*.json` (0 violation ; 36 à 45 règles réussies par page), `*_e06_mobile.png`, `*_e01_connexion_refusee.png`.

**Bonnes pratiques appliquées.** `lang="fr"`, lien d'évitement « Aller au contenu », étiquettes `<label>` associées, contraste suffisant, focus visible, rôles ARIA `status` et `alert` pour les messages, tableaux avec `scope`. Les messages d'erreur métier sont explicites (« Quota atteint : 3 prêts simultanés maximum »).

**Défauts trouvés et corrigés pendant le développement (DR1, DR2).** Un filtre « Toutes catégories » provoquait une erreur 422. La page défilait horizontalement sur mobile (591 px pour un écran de 390 px).

## 6.5 Fiabilité (maturité, tolérance aux pannes, récupérabilité)

**Exigence.** Comportement stable en cas d'erreur ou de panne : pas de perte ni d'incohérence de données, reprise correcte.

| Test | Scénario | Avant | Après |
|---|---|---|---|
| F01 | Panne au milieu de la validation d'un prêt | ❌ prêt EN_COURS sur un exemplaire DISPONIBLE | ✅ rollback complet |
| F02 | Panne au milieu d'un retour | ❌ état incohérent | ✅ |
| F03 | Deux bibliothécaires valident en même temps deux demandes sur le même exemplaire | ❌ **2 prêts actifs** sur 1 exemplaire | ✅ 1 seul (`UPDATE … WHERE statut = 'DISPONIBLE'`) |
| F04 | Service tiers injoignable | ❌ 404 trompeur | ✅ 503 et application disponible |
| F05 | Arrêt puis redémarrage de l'application | ✅ données intactes | ✅ |
| F06 | Double clic sur « Retour » | ✅ 409, pas de double pénalité | ✅ |
| F07 | JSON malformé, corps vide, 100 Ko de texte | ✅ 4xx | ✅ |
| F08 | Session réutilisable après une erreur d'intégrité | ✅ | ✅ |
| F09 | Numéro de page démesuré (ajouté après ZAP) | (❌ 500, constaté par ZAP et D12) | ✅ 422 |

**Preuves.** `reports/avant/fiabilite/tests_fiabilite.html` (6 réussis, 4 en échec) et `reports/apres/fiabilite/tests_fiabilite.html` (12/12).

## 6.6 Sécurité (confidentialité, intégrité, non-répudiation, authenticité, responsabilité)

**Exigence.**
- Authentification robuste et contrôle d'accès par rôle.
- Absence de failles de l'OWASP Top 10.
- 0 alerte High en SAST et en DAST, 0 CVE dans les dépendances.

Détails complets : **document 05** (analyse alerte par alerte, faux positifs, comparaison SAST / DAST).

| Contrôle | Avant | Après | Preuve |
|---|---|---|---|
| Bandit (SAST) | 8 alertes : 2 High, 3 Medium, 3 Low | 0 | `reports/*/sast/bandit.html` |
| pip-audit (SCA) | 37 entrées (24 avis) : Jinja2, PyJWT, urllib3 | 0 | `reports/*/sca/pip-audit.txt` |
| OWASP ZAP (scan complet) | 20 alertes, dont 5 High | 6 informatives, 0 High / Medium / Low | `reports/*/dast/zap.html` |
| Contrôles D01-D12 | 0/12 | 12/12 | `reports/*/dast/verifications_dast.md` |
| Tests de confirmation S01-S15 | 0/20 | 23/23 | `reports/*/securite/tests_securite.html` |

Sous-caractéristiques ISO 25010 couvertes :
- **Confidentialité** : V01, V04, V06, V11.
- **Intégrité** : V02, V05, V15, V17.
- **Authenticité** : V07, V08, V16.
- **Responsabilité** : V13, avec le journal d'audit horodaté (utilisateur, action, IP).

## 6.7 Maintenabilité (modularité, analysabilité, modifiabilité, testabilité)

**Exigence.** Code en couches, couverture des lignes ≥ 85 %, complexité cyclomatique ≤ 10 par fonction, 0 alerte du linter.

| Mesure | Avant | Après | Outil / preuve |
|---|---|---|---|
| Couverture des lignes / branches | 91,5 % / 76,9 % | 90,4 % / 75,8 % | pytest-cov : `reports/*/tests/couverture/index.html` |
| Complexité cyclomatique moyenne / maximale | 1,88 / 9 | 2,0 / 9 | Radon : `qualite/radon_complexite.txt` |
| Indice de maintenabilité (minimum par fichier) | ≥ 37 (rang A) | ≥ 36,9 (rang A) | Radon : `qualite/radon_maintenabilite.txt` |
| Alertes Ruff (style, bugs, sécurité, complexité) | **35** | **0** | `qualite/ruff.txt` |

**Analyse.**
- **Modularité.** L'architecture est en couches (présentation / métier / données, document 01 §1.3).
- **Testabilité.** Les règles métier sont des fonctions pures, testables sans base de données.
- **Modifiabilité.** Chaque correction de sécurité a touché peu de fichiers, et l'historique Git la rend traçable (un commit par faille).
- La légère baisse de couverture vient du code défensif ajouté en v2 (journalisation, gestion d'erreurs). Elle reste au-dessus du seuil de 85 %.
- Pendant le refactoring de la v2, Radon a signalé deux fonctions à 11 (`creer_app`, `authentifier`). Elles ont été découpées.

## 6.8 Portabilité (adaptabilité, facilité d'installation, remplaçabilité)

**Exigence.** Installation reproductible par un tiers sur une autre machine, par script ou par conteneur. Fonctionnement sur un autre système d'exploitation, une autre version de Python et un autre SGBD.

**Moyens.**
- `Dockerfile` : image python:3.13-slim, utilisateur non root, healthcheck.
- `docker-compose.yml` : application + PostgreSQL 17, secrets dans `.env`.
- Guide d'installation (document 08).
- CI GitHub Actions : Linux, Windows et macOS × Python 3.11, 3.12 et 3.13, plus E2E et conteneur.
- Script `scripts/portabilite.py`.

| Test | Environnement | Résultat | Preuve |
|---|---|---|---|
| **P1** Installation par conteneur | `docker compose up --build -d --wait` sur Linux (Alpine/Debian), avec **PostgreSQL 17.12** au lieu de SQLite. Secrets générés pour l'occasion | ✅ Construction et démarrage en **34 s**. Base créée et remplie automatiquement (10 000 livres, 20 075 exemplaires). Contrôles DAST **12/12** et Newman **38/38** sur le conteneur | `reports/portabilite/p1_*.txt`, `p1_postgresql.txt`, `p1_dast_conteneur.md`, `p1_newman.json` |
| **P2** Autre OS et autre version de Python | Conteneur neuf `python:3.11-slim` (Debian Linux, **Python 3.11.18**) ; développement sous macOS avec Python 3.13 | ✅ Installation des dépendances, puis **175 tests réussis** (unitaires, intégration, sécurité, fiabilité) en 15 s | `reports/portabilite/p2_tests_linux_python311.txt`, `p2_junit.xml` |
| **P3** Intégration continue multi-plateforme | GitHub Actions : Ubuntu, Windows, macOS × Python 3.11, 3.12, 3.13, plus E2E et conteneur | Workflow livré (`.github/workflows/ci.yml`) et déclenché par le push sur GitHub. Résultat à consulter dans l'onglet *Actions* du dépôt : **il n'est pas reporté ici tant qu'il n'a pas été vérifié** (règle d'or) | `.github/workflows/ci.yml` |

**Remplaçabilité.** Le même code tourne sur SQLite et sur PostgreSQL, sans modification, grâce à l'ORM : seule la variable `DATABASE_URL` change.

---

## Conclusion

Les **8 caractéristiques** atteignent leur critère de sortie en v2.0, avec des preuves générées par des outils et versionnées dans `reports/`.

La démarche avant / après montre que chaque couche de test a détecté des défauts réels. Plusieurs défauts **non prévus** ont été découverts par les outils eux-mêmes :
- ZAP : CSRF (V17) et dépassement d'entier (DR5) ;
- Newman : erreur 500 à la suppression (DR4) ;
- Playwright : défauts d'ergonomie (DR1, DR2).

Aucun outil, pris seul, n'aurait suffi.
