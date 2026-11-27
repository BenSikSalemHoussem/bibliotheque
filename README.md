# BiblioTech : projet Qualité logicielle et automatisation des tests

Application de **gestion de bibliothèque** (catalogue, exemplaires, prêts, réservations, pénalités), développée pour répondre au cahier des charges *« Développement d'une application logicielle conforme à la norme ISO/IEC 25010 »*. Elle est accompagnée d'une **stratégie de tests automatisés multi-couches**, avec des preuves réelles d'exécution.

## La démarche : mesurer avant, corriger, mesurer après

Le projet a été évalué dans **deux versions** :

| Version | Contenu | Rapports |
|---|---|---|
| v1.0 (vulnérable) | Application complète et fonctionnelle. **16 failles de sécurité** (V01-V16) et **3 défauts de qualité** (Q01-Q03) y sont introduits volontairement | `reports/avant/` |
| v2.0 (corrigée) | Mêmes fonctionnalités. Chaque faille est corrigée, avec son test de confirmation | `reports/apres/` |

La **même campagne de tests** (`python -m scripts.campagne`) est exécutée sur les deux versions. La comparaison sert de preuve pour chacune des 8 caractéristiques ISO 25010. Les outils ont aussi trouvé des défauts **non prévus** (CSRF, dépassement d'entier, erreur 500 à la suppression). Ils sont documentés et corrigés.

## Contenu du dossier

```
app/            Application FastAPI (API REST + interface web Jinja2)
tests/
  unit/         Règles métier (partitions, valeurs limites, automates)      pytest
  integration/  API <-> base de données, rôles, audit, interface web         pytest + TestClient
  api/          Contrat d'API (codes HTTP, structure JSON)                     Postman / Newman
  e2e/          Parcours utilisateurs, 3 navigateurs, accessibilité           Playwright + axe-core
  perf/         Charge : 20 utilisateurs simultanés                           Locust
  reliability/  Pannes, atomicité, concurrence, redémarrage                   pytest
  security/     Un test de confirmation par faille                            pytest
scripts/        seed.py (10 000 livres), campagne.py (toutes les couches), verifications_dast.py
reports/        avant/  apres/  portabilite/   (preuves générées par les outils)
docs/           Les 8 documents du projet (voir ci-dessous)
Dockerfile, docker-compose.yml, .github/workflows/ci.yml
```

## Documents livrables

| # | Document | Contenu |
|---|---|---|
| 01 | [Rapport de conception](docs/01_rapport_conception.md) | Architecture en couches, modèle de données, rôles, workflows, choix techniques |
| 02 | [Règles métier](docs/02_regles_metier.md) | RM1 à RM9 et leurs tests |
| 03 | [Catalogue des failles](docs/03_catalogue_vulnerabilites.md) | V01-V17, Q01-Q03, DR1-DR5 : OWASP, CWE, emplacement, exploitation, correction |
| 04 | [Plan de test](docs/04_plan_de_test.md) | Stratégie multi-couches, outils, critères de sortie |
| 05 | [Rapport de sécurité avant / après](docs/05_rapport_securite_avant_apres.md) | SAST, SCA, DAST (ZAP), D01-D12, analyse des alertes et des faux positifs |
| 06 | [Matrice de traçabilité](docs/06_matrice_tracabilite.md) | Exigence ↔ test ↔ outil ↔ résultat |
| 07 | [Rapport de conformité ISO 25010](docs/07_rapport_conformite_iso25010.md) | Les 8 caractéristiques : exigence, preuve, mesure avant / après |
| 08 | [Guide d'installation](docs/08_guide_installation.md) | Docker ou Python, comptes de démonstration, commandes de test |

**Versions PDF** (plus lisibles, pour le rendu) : dossier [`docs/pdf/`](docs/pdf/), un PDF par document et un dossier complet réunissant les 8 documents, [`BiblioTech_dossier_complet.pdf`](docs/pdf/BiblioTech_dossier_complet.pdf). Les régénérer après une modification : `python -m scripts.exporter_pdf` (Chrome ou Chromium requis).

## Démarrage rapide

```bash
cp .env.exemple .env            # puis choisir SECRET_KEY et ADMIN_PASSWORD
docker compose up --build -d --wait
# -> http://127.0.0.1:8000  (biblio@bibliotech.tn / Biblio#2026, adherent@bibliotech.tn / Adherent#2026)
```

Sans Docker : voir le [guide d'installation](docs/08_guide_installation.md).

## Stack

Python 3.13 · FastAPI · SQLAlchemy 2 · Jinja2 · SQLite / PostgreSQL 17 · JWT + PBKDF2 · Docker Compose.

Outils de test : pytest, pytest-cov, Playwright, axe-core, Newman, Locust, Bandit, pip-audit, OWASP ZAP, Ruff, Radon, GitHub Actions.

> ⚠️ Ne jamais exposer la version v1.0 (vulnérable) sur un réseau. Elle est volontairement vulnérable et ne sert qu'à l'apprentissage.
