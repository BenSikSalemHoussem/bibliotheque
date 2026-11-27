# 8. Guide d'installation et d'exécution

Deux méthodes : **A. Docker** (recommandée, une seule commande) ou **B. Python local** (développement et exécution des tests).

## A. Avec Docker (application + PostgreSQL)

Prérequis : Docker Desktop (Windows / macOS) ou Docker Engine + Compose v2 (Linux).

```bash
cd "projet Qualité logicielle et automatisation des tests"
cp .env.exemple .env        # Windows PowerShell : Copy-Item .env.exemple .env
# Éditer .env : choisir SECRET_KEY (longue valeur aléatoire) et ADMIN_PASSWORD
docker compose up --build -d --wait
```

Ouvrir **http://127.0.0.1:8000**. Au premier démarrage, le conteneur crée les tables et 10 000 livres de démonstration (environ 30 s).

Arrêt : `docker compose down` (les données restent dans un volume). Remise à zéro : `docker compose down -v`.

## B. En local avec Python

Prérequis : Python **3.11 à 3.13**, Git. Node.js 18 ou plus (seulement pour Newman).

```bash
python3 -m venv .venv
source .venv/bin/activate              # Windows : .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
python -m playwright install chromium firefox webkit   # pour les tests E2E

export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export ADMIN_PASSWORD='Admin#2026x'    # Windows : $env:ADMIN_PASSWORD='Admin#2026x'
python -m scripts.seed --reset         # base SQLite bibliotech.db + données de démo
python -m app                          # http://127.0.0.1:8000
```

## Comptes de démonstration

| Rôle | E-mail | Mot de passe |
|---|---|---|
| Administrateur | admin@bibliotech.tn | valeur de `ADMIN_PASSWORD` |
| Bibliothécaire | biblio@bibliotech.tn | `Biblio#2026` |
| Adhérent | adherent@bibliotech.tn, adherent1 à adherent50@bibliotech.tn | `Adherent#2026` |

Documentation interactive de l'API : **http://127.0.0.1:8000/docs**.

## Exécuter les tests

| Commande | Couche |
|---|---|
| `python -m pytest tests/unit tests/integration --cov=app` | unitaires + intégration + couverture |
| `python -m pytest tests/security -v` | tests de sécurité S01-S14 |
| `python -m pytest tests/reliability -v` | tests de fiabilité F01-F08 |
| `python -m pytest tests/e2e -v` | E2E sur 3 navigateurs (démarre son propre serveur) |
| `bandit -r app` | SAST |
| `pip-audit -r requirements.txt` | SCA |
| `ruff check app scripts` ; `radon cc app -s -a` | qualité du code |
| `python -m scripts.verifications_dast --url http://127.0.0.1:8000` | DAST D01-D10 (application lancée) |
| `npx -y newman run tests/api/bibliotech.postman_collection.json --env-var baseUrl=http://127.0.0.1:8000` | tests d'API (application lancée) |
| `locust -f tests/perf/locustfile.py --headless -u 20 -r 5 -t 60s --host http://127.0.0.1:8000` | charge |
| **`python -m scripts.campagne --phase derniers`** | **toutes les couches**, rapports dans `reports/derniers/` |

Scan OWASP ZAP (Docker requis, application lancée sur le port 8000) :

```bash
docker run --rm -v "$PWD/reports/derniers:/zap/wrk:rw" ghcr.io/zaproxy/zaproxy:stable \
  zap-full-scan.py -t http://host.docker.internal:8000 -m 2 -r zap.html -I
```

## Rejouer la comparaison avant / après

Les résultats de la version vulnérable sont conservés dans `reports/avant/`. Pour rejouer la campagne sur la version corrigée et comparer avec `reports/apres/` :

```bash
pip install -r requirements.txt
python -m scripts.campagne --phase apres_bis
```

## Dépannage

| Problème | Solution |
|---|---|
| `Le port 8000 est déjà utilisé` | Arrêter l'autre serveur, ou `python -m scripts.campagne --port 8001` |
| Les tests E2E échouent avec « Executable doesn't exist » | `python -m playwright install chromium firefox webkit` |
| `docker compose` : « Définir SECRET_KEY » | Créer le fichier `.env` à partir de `.env.exemple` |
| Connexion refusée avec un message de blocage | Compte bloqué 15 min après 5 échecs (règle de sécurité V08) |
| ZAP ne joint pas l'application | Sur Linux, ajouter `--add-host=host.docker.internal:host-gateway` à `docker run` |
