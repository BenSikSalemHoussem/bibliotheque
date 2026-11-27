"""Test de charge (efficacité de performance) avec Locust.

Profil : 20 utilisateurs simultanés (18 adhérents, 2 bibliothécaires).
Exigence : temps de réponse p95 < 500 ms sur les requêtes de consultation.
La connexion est mesurée à part (hachage volontairement lent : voir rapport).

Lancement (serveur démarré sur http://127.0.0.1:8000) :
  locust -f tests/perf/locustfile.py --headless -u 20 -r 5 -t 60s \
         --host http://127.0.0.1:8000 --csv reports/derniers/perf/locust --html reports/derniers/perf/locust.html
"""

import itertools
import random

from locust import HttpUser, between, task

MOTS = ["mer", "code", "nuit", "jardin", "temps", "python", "médina", "rêve", "voyage", "secret"]
NUMEROS = itertools.count(1)


class Adherent(HttpUser):
    weight = 9
    wait_time = between(0.5, 1.5)

    def on_start(self):
        # adherent10..49 : les comptes 3 à 5 servent aux vérifications DAST (D08 en bloque un).
        n = (next(NUMEROS) % 40) + 10
        r = self.client.post("/api/auth/connexion", name="POST /api/auth/connexion",
                             json={"email": f"adherent{n}@bibliotech.tn", "mot_de_passe": "Adherent#2026"})
        self.entetes = {"Authorization": f"Bearer {r.json().get('access_token', '')}"}

    @task(5)
    def rechercher_api(self):
        self.client.get("/api/livres", params={"q": random.choice(MOTS)}, name="GET /api/livres?q=")

    @task(3)
    def page_catalogue(self):
        self.client.get("/catalogue", params={"q": random.choice(MOTS)}, name="GET /catalogue?q=")

    @task(2)
    def fiche_livre(self):
        self.client.get(f"/api/livres/{random.randint(1, 10_000)}", name="GET /api/livres/{id}")

    @task(1)
    def filtre_categorie(self):
        self.client.get("/api/livres", params={"categorie_id": random.randint(1, 12), "page": random.randint(1, 20)},
                        name="GET /api/livres?categorie_id=")

    @task(1)
    def mes_prets(self):
        self.client.get("/api/prets", headers=self.entetes, name="GET /api/prets")


class Bibliothecaire(HttpUser):
    weight = 1
    wait_time = between(1, 2)

    def on_start(self):
        r = self.client.post("/api/auth/connexion", name="POST /api/auth/connexion",
                             json={"email": "biblio@bibliotech.tn", "mot_de_passe": "Biblio#2026"})
        self.entetes = {"Authorization": f"Bearer {r.json().get('access_token', '')}"}

    @task(2)
    def tableau_de_bord(self):
        self.client.get("/api/tableau-de-bord", headers=self.entetes, name="GET /api/tableau-de-bord")

    @task(1)
    def prets_en_cours(self):
        self.client.get("/api/prets", params={"statut": "EN_COURS"}, headers=self.entetes,
                        name="GET /api/prets?statut=")
