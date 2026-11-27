# 6. Matrice de traçabilité

Chaque exigence est reliée à ses tests, aux outils utilisés et au **résultat réellement obtenu**. Sources : `reports/avant/resume.json` (v1.0, version vulnérable) et `reports/apres/resume.json` (v2.0, version corrigée).

Légende : ✅ conforme, ❌ non conforme. « Avant » désigne la v1.0 volontairement vulnérable, « Après » la v2.0.

## 6.1 Exigences fonctionnelles (cahier des charges §4)

| Exigence | Tests | Outil | Avant | Après | Preuve |
|---|---|---|---|---|---|
| EF1 Authentification, 3 rôles aux droits différenciés | `test_trois_roles_droits_differencies`, `test_crud_utilisateurs_par_admin`, E05, Newman A02-A04, A07, A08, A18 | pytest, Playwright, Newman | ✅ | ✅ | `reports/*/tests/unitaires_integration.html`, `e2e/`, `api/newman.html` |
| EF2 ≥ 4 entités liées (1-N, N-N), CRUD complet | `test_creer_lire_modifier_supprimer_livre`, `test_crud_categorie`, `test_crud_auteur`, `test_crud_exemplaire`, Newman A09-A23 | pytest, Newman | ✅ (sauf la suppression d'un livre déjà prêté : 500, DR4) | ✅ | idem. Avant : Newman 32/34 ; après : 38/38 |
| EF3 Workflow à statuts avec règles de transition | `test_workflow_complet_*`, `test_rm8_*` (25 transitions), E03, Newman A13-A16 | pytest, Playwright, Newman | ✅ | ✅ | idem |
| EF4 Tableau de bord, indicateurs et filtres | `test_tableau_de_bord_indicateurs_et_filtres`, E04, Newman A17 | pytest, Playwright, Newman | ✅ | ✅ | `e2e/*_e04_tableau_de_bord.png` |
| EF5 Recherche sur une entité à fort volume (10 000 livres) | `test_recherche_*` (6 tests), E02, Newman A05-A06, Locust | pytest, Playwright, Newman, Locust | ✅ | ✅ | `e2e/*_e02_recherche.png`, `perf/locust.html` |
| EF6 Journal d'audit (qui, quoi, quand) | `test_journal_audit_trace_les_actions_sensibles`, `test_page_audit_admin`, S13 | pytest | ✅ (sauf les échecs de connexion, non tracés : V13) | ✅ | `securite/tests_securite.html` |
| EF7 Règles métier RM1-RM9 | voir document 02 (tests `test_rm1_*` à `test_rm9_*`) | pytest | ✅ | ✅ | `tests/unitaires_integration.html` |
| Bilan : tests unitaires et d'intégration | 133 (v1.0), 140 (v2.0, tests DR4 et DR6 ajoutés) | pytest | **133/133** | **140/140** | `tests/unitaires_integration.xml` |
| Bilan : tests E2E (3 navigateurs) | E01-E07 | Playwright | **22/22** (+8 ignorés) | **22/22** (+8 ignorés) | `e2e/tests_e2e.html` |
| Bilan : tests d'API | A01-A20 (v1.0), A01-A23 (v2.0) | Newman | **32/34** assertions (DR4) | **38/38** | `api/newman.html` |

## 6.2 Exigences de qualité ISO/IEC 25010 (cahier des charges §6)

| # | Caractéristique | Exigence mesurable | Tests / contrôles | Outil(s) | Résultat avant | Résultat après |
|---|---|---|---|---|---|---|
| Q-6.1 | Aptitude fonctionnelle | 100 % des tests fonctionnels réussis | unitaires, intégration, Newman, E2E | pytest, Newman, Playwright | ❌ 133/133, 22/22, mais Newman 32/34 | ✅ 140/140, 22/22, 38/38 |
| Q-6.2 | Efficacité de performance | p95 < 500 ms par requête de consultation, 20 utilisateurs, 0 % d'erreur | `tests/perf/locustfile.py` (60 s), `scripts/compter_requetes.py` | Locust | ✅ p95 max **240 ms**, 0 erreur, 94 requêtes SQL par page | ✅ p95 max **61 ms**, 0 erreur, 4 requêtes SQL par page |
| Q-6.3 | Compatibilité | Parcours réussis sur ≥ 2 navigateurs ; coexistence avec l'API Open Library | E01-E06 × {Chromium, Firefox, WebKit} ; F04, S14 | Playwright, pytest | ✅ navigateurs ; ❌ panne Open Library masquée (F04) | ✅ 3 navigateurs ; ✅ 503 maîtrisé |
| Q-6.4 | Facilité d'utilisation | 0 violation axe grave ou critique ; parcours E2E ; pas de défilement horizontal à 390 px | E07 (4 pages), E01-E06, E06 mobile | axe-core, Playwright | ✅ 0 violation (36 à 45 règles réussies par page) | ✅ 0 violation |
| Q-6.5 | Fiabilité | Pas d'incohérence de données en cas de panne ou de concurrence ; récupération après redémarrage | F01-F09 | pytest | ❌ **6/10** (F01, F02, F03, F04 en échec) | ✅ **12/12** |
| Q-6.6 | Sécurité | 0 alerte Bandit High/Medium ; 0 CVE ; 0 alerte ZAP High ; S01-S15 et D01-D12 conformes | S01-S15, D01-D12, scan complet | Bandit, pip-audit, ZAP, pytest | ❌ Bandit 8 (2 H / 3 M), 37 CVE, ZAP 5 High, D 0/12, S 0/20 | ✅ Bandit 0, 0 CVE, ZAP 0 High (6 Info), D 12/12, S 23/23 |
| Q-6.7 | Maintenabilité | Couverture des lignes ≥ 85 % ; complexité ≤ 10 par fonction ; 0 alerte Ruff | couverture, Radon, Ruff | pytest-cov, Radon, Ruff | ❌ couverture 91,5 %, complexité max 9, **35 alertes Ruff** | ✅ couverture 90,4 %, complexité max 9 (moyenne 2,0), **0 alerte Ruff** |
| Q-6.8 | Portabilité | Installation reproductible ; autre OS, autre version de Python, autre SGBD | P1 docker compose + PostgreSQL ; P2 Linux Python 3.11 ; CI 3 OS × 3 versions | Docker, GitHub Actions | – (non conteneurisée en v1.0) | voir `reports/portabilite/` et le document 07 |

## 6.3 Failles de sécurité : exigence ↔ test ↔ résultat

| Faille | Exigence de sécurité | Test(s) de confirmation | Outil qui détecte | Avant | Après |
|---|---|---|---|---|---|
| V01 | Aucune entrée utilisateur interprétée comme du SQL | S01, S01b, D04, D05 | Bandit B608, ZAP, pytest | ❌ fuite des comptes | ✅ |
| V02 | Texte saisi jamais exécuté | S02, D03 | ZAP, pytest | ❌ | ✅ |
| V04 | Un adhérent n'accède qu'à ses prêts | S03 | pytest | ❌ 200 | ✅ 404 |
| V05 | Suppression d'un livre réservée au personnel | S04 | pytest | ❌ 204 | ✅ 403 |
| V06 | Mots de passe hachés lentement et salés | S06 | Bandit B324, pytest | ❌ MD5 | ✅ PBKDF2 |
| V07 | Aucun secret dans le code, session courte | S07, S07b, S07c, D09 | Bandit B105, pytest | ❌ | ✅ |
| V08 | Blocage après 5 échecs | S08, D08 | pytest | ❌ 200 | ✅ 429 |
| V09 | En-têtes de sécurité | S10 (×3), D01, D02 | ZAP, pytest | ❌ | ✅ |
| V10 | Cookie HttpOnly et SameSite | S11, D07 | pytest | ❌ | ✅ |
| V11 | Aucune trace technique | S12, S12b, D06 | ZAP, pytest | ❌ trace Python et SQL | ✅ |
| V12 | Aucune dépendance vulnérable connue | pip-audit | pip-audit | ❌ 37 (24 avis) | ✅ 0 |
| V13 | Échecs de connexion journalisés | S13 | pytest | ❌ | ✅ |
| V14 | Appel externe : TLS, délai, erreurs | S14, F04 | Bandit B501/B113/B110, pytest | ❌ | ✅ |
| V15 | Rôle non modifiable à l'inscription | S05, D10 | pytest | ❌ ADMIN obtenu | ✅ ADHERENT |
| V16 | Mots de passe robustes | S09 | pytest | ❌ « 1 » accepté | ✅ 422 |
| V17 | Jeton anti-CSRF sur les formulaires | S15, S15b, S15c, D11 | **ZAP** | ❌ | ✅ 403 sans jeton |
| DR4 | Pas d'erreur 500 à la suppression | `test_suppression_refusee_si_historique_de_prets`, Newman A19 | **Newman** | ❌ 500 | ✅ 409 |
| DR5 | Pas d'erreur 500 sur une entrée démesurée | F09, D12 | **ZAP** | ❌ 500 | ✅ 422 |
| DR6 | Validation cohérente des filtres | `test_filtre_invalide_refuse` | **ZAP** (faux positifs) | – | ✅ 400 |
