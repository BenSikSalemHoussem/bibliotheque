# Raccourcis (macOS / Linux). Sous Windows, lancer les commandes python équivalentes.
PY ?= .venv/bin/python

installer:            ## Crée l'environnement et installe tout
	python3 -m venv .venv
	$(PY) -m pip install -r requirements.txt -r requirements-dev.txt
	$(PY) -m playwright install chromium firefox webkit

donnees:              ## Base de démonstration (10 000 livres)
	$(PY) -m scripts.seed --reset

lancer:               ## Démarre l'application sur http://127.0.0.1:8000
	$(PY) -m app

tests:                ## Tests unitaires + intégration + couverture
	$(PY) -m pytest tests/unit tests/integration --cov=app --cov-report=term

tests-securite:
	$(PY) -m pytest tests/security -v

tests-fiabilite:
	$(PY) -m pytest tests/reliability -v

tests-e2e:
	$(PY) -m pytest tests/e2e -v

campagne:             ## Toutes les couches, rapports dans reports/derniers/
	$(PY) -m scripts.campagne --phase derniers

docker:               ## Application + PostgreSQL dans des conteneurs
	docker compose up --build -d
