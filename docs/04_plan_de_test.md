# 4. Plan de test (stratégie multi-couches)

Le vocabulaire suit l'ISTQB, comme dans les cours du module.

## 4.1 Objectifs

1. Vérifier que les exigences fonctionnelles du §4 du cahier des charges sont implémentées et exactes.
2. Vérifier, pour chacune des 8 caractéristiques ISO/IEC 25010, une exigence mesurable (§4.4).
3. Prouver la présence des failles en v1.0, puis leur disparition en v2.0 (tests de confirmation), sans régression.

## 4.2 Objet du test et environnement

| Élément | Valeur |
|---|---|
| Objet | BiblioTech : version vulnérable v1.0 (avant) et version sécurisée v2.0 (après) |
| Poste de test | macOS, Python 3.13, Node 24, Docker Desktop |
| Données | `scripts/seed.py` : 10 000 livres, 20 000 exemplaires, 53 comptes, 300 prêts historiques (générateur aléatoire à graine fixe, donc reproductible) |
| Bases | SQLite (tests, campagne), PostgreSQL 17 (conteneur, portabilité) |
| Navigateurs | Chromium, Firefox, WebKit (moteur de Safari) via Playwright |

## 4.3 Niveaux, types de test et outils

| Couche | Niveau / type ISTQB | Technique | Outil | Emplacement | Caractéristique ISO |
|---|---|---|---|---|---|
| Tests unitaires | Composant, fonctionnel | Boîte noire : partitions, valeurs limites, transitions d'état, tables de décision | pytest | `tests/unit` | Aptitude fonctionnelle, maintenabilité |
| Tests d'intégration | Intégration API ↔ base, fonctionnel | Scénarios par règle métier et par rôle | pytest + TestClient | `tests/integration` | Aptitude fonctionnelle, fiabilité |
| Tests d'API (contrat) | Système, boîte noire | Codes HTTP, structure JSON, règles | Postman / **Newman** | `tests/api` | Aptitude fonctionnelle, compatibilité |
| Tests E2E | Système / acceptation | Parcours utilisateurs réels | **Playwright** (3 navigateurs) | `tests/e2e` | Aptitude fonctionnelle, facilité d'utilisation, compatibilité |
| Accessibilité | Non fonctionnel | Règles WCAG 2.1 A/AA | **axe-core** | `tests/e2e` (E07) | Facilité d'utilisation |
| Performance | Non fonctionnel (charge) | 20 utilisateurs simultanés, 60 s | **Locust** | `tests/perf` | Efficacité de performance |
| Fiabilité | Non fonctionnel | Injection de pannes, concurrence, redémarrage | pytest | `tests/reliability` | Fiabilité |
| Sécurité (tests) | Non fonctionnel, confirmation | Un test par faille V01-V16 | pytest | `tests/security` | Sécurité |
| SAST | Test statique | Analyse du code source | **Bandit**, Ruff (règles S) | `scripts/campagne.py` | Sécurité, maintenabilité |
| SCA | Test statique | Recherche de CVE dans les dépendances | **pip-audit** | idem | Sécurité |
| DAST | Dynamique, boîte noire | Vérifications D01-D10 + scan passif et actif | `scripts/verifications_dast.py`, **OWASP ZAP** | idem | Sécurité |
| Qualité du code | Test statique | Complexité cyclomatique, indice de maintenabilité, style | **Radon**, **Ruff**, pytest-cov | idem | Maintenabilité |
| Portabilité | Installation | Installation propre dans un conteneur, autre OS, autre version de Python, autre SGBD | **Docker Compose**, GitHub Actions | `Dockerfile`, `.github/workflows/ci.yml` | Portabilité |

## 4.4 Critères de sortie (exigences mesurables)

| # | Caractéristique | Critère de sortie |
|---|---|---|
| C1 | Aptitude fonctionnelle | 100 % des tests unitaires, d'intégration, API et E2E réussis |
| C2 | Efficacité de performance | p95 < 500 ms sur chaque requête de consultation, 20 utilisateurs simultanés, 0 % d'erreur |
| C3 | Compatibilité | Parcours E2E réussis sur Chromium, Firefox et WebKit. Coexistence avec l'API Open Library (réponse correcte ou 503 maîtrisé) |
| C4 | Facilité d'utilisation | 0 violation axe « serious » ou « critical ». Parcours E2E réussis. Pas de défilement horizontal à 390 px |
| C5 | Fiabilité | Tests F01-F08 réussis : pas de perte ni d'incohérence de données en cas de panne ou de concurrence |
| C6 | Sécurité | 0 alerte Bandit High/Medium. 0 CVE (pip-audit). 0 alerte ZAP High. Alertes Medium/Low justifiées. Tests S01-S14 et D01-D10 conformes |
| C7 | Maintenabilité | Couverture des lignes ≥ 85 %. Complexité cyclomatique ≤ 10 par fonction. 0 alerte Ruff |
| C8 | Portabilité | `docker compose up` sur une machine propre avec PostgreSQL : application saine. Campagne réussie dans un conteneur Linux avec une autre version de Python |

**Verdict** : réussi si tous les critères de sortie sont atteints en v2.0. Les critères non atteints sont listés dans le document 07, avec leur justification.

## 4.5 Exécution

- Campagne complète : `python -m scripts.campagne --phase <avant|apres>`. Les preuves sont écrites dans `reports/<phase>/`.
- Chaque outil qui n'a pas pu s'exécuter est marqué « NON EXÉCUTÉ » avec la raison, au lieu d'un résultat inventé (règle d'or).
- En intégration continue, `.github/workflows/ci.yml` rejoue l'analyse statique, les tests (3 OS × 3 versions de Python), les tests E2E et le conteneur.
