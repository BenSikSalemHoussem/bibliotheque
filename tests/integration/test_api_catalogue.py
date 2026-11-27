"""Tests d'intégration API <-> base : CRUD catalogue, recherche, contrôle d'accès."""

import pytest

from app.services.regles import calculer_cle_isbn13

pytestmark = pytest.mark.integration

NOUVEL_ISBN = calculer_cle_isbn13("978123456789")


def test_creer_lire_modifier_supprimer_livre(client, h, catalogue):
    corps = {"isbn": NOUVEL_ISBN, "titre": "Le Petit Prince", "annee": 1943,
             "categorie_id": catalogue["categories"]["roman"],
             "auteur_ids": [catalogue["auteurs"]["camus"]]}
    r = client.post("/api/livres", json=corps, headers=h["biblio"])
    assert r.status_code == 201, r.text
    livre = r.json()
    assert livre["categorie"]["nom"] == "Roman"
    assert livre["auteurs"][0]["nom"] == "Albert Camus"

    r = client.get(f"/api/livres/{livre['id']}")
    assert r.status_code == 200 and r.json()["titre"] == "Le Petit Prince"

    r = client.patch(f"/api/livres/{livre['id']}", json={"titre": "Le Petit Prince (éd. 2)"},
                     headers=h["biblio"])
    assert r.status_code == 200 and r.json()["titre"] == "Le Petit Prince (éd. 2)"

    assert client.delete(f"/api/livres/{livre['id']}", headers=h["biblio"]).status_code == 204
    assert client.get(f"/api/livres/{livre['id']}").status_code == 404


@pytest.mark.parametrize("isbn", ["123", "9782070360025", "abcdefghijklm"])
def test_rm6_isbn_invalide_refuse(client, h, isbn):
    r = client.post("/api/livres", json={"isbn": isbn, "titre": "X"}, headers=h["biblio"])
    assert r.status_code == 409
    assert r.json()["regle"] == "RM6"


def test_rm6_isbn_unique(client, h, catalogue):
    existant = client.get(f"/api/livres/{catalogue['livres'][0]}").json()["isbn"]
    r = client.post("/api/livres", json={"isbn": existant, "titre": "Doublon"}, headers=h["biblio"])
    assert r.status_code == 409 and r.json()["regle"] == "RM6"


def test_suppression_refusee_si_pret_actif(client, h, catalogue):
    client.post("/api/prets", json={"exemplaire_id": catalogue["exemplaires"]["l3"]},
                headers=h["adherent"])
    r = client.delete(f"/api/livres/{catalogue['livres'][2]}", headers=h["biblio"])
    assert r.status_code == 409


def test_suppression_refusee_si_historique_de_prets(client, h, catalogue, comptes):
    """DR4 (trouvé par Newman) : un livre déjà prêté garde son historique ; 409 au lieu de 500."""
    r = client.post("/api/prets", headers=h["biblio"], json={
        "exemplaire_id": catalogue["exemplaires"]["l2"], "adherent_id": comptes["adherent"].id})
    client.post(f"/api/prets/{r.json()['id']}/retour", headers=h["biblio"])
    r = client.delete(f"/api/livres/{catalogue['livres'][1]}", headers=h["biblio"])
    assert r.status_code == 409 and r.json()["regle"] == "INTEGRITE"
    r = client.delete(f"/api/exemplaires/{catalogue['exemplaires']['l2']}", headers=h["biblio"])
    assert r.status_code == 409
    assert client.get(f"/api/livres/{catalogue['livres'][1]}").status_code == 200


def test_creation_livre_interdite_adherent_et_anonyme(client, h):
    corps = {"isbn": NOUVEL_ISBN, "titre": "X"}
    assert client.post("/api/livres", json=corps, headers=h["adherent"]).status_code == 403
    assert client.post("/api/livres", json=corps).status_code == 401


def test_validation_entrees(client, h):
    r = client.post("/api/livres", json={"isbn": NOUVEL_ISBN, "titre": "", "annee": 3000},
                    headers=h["biblio"])
    assert r.status_code == 422


# --- Recherche ------------------------------------------------------------------------------------


def test_recherche_par_titre_insensible_casse(client, catalogue):
    r = client.get("/api/livres", params={"q": "PESTE"})
    assert r.status_code == 200
    assert [livre["titre"] for livre in r.json()["resultats"]] == ["La Peste"]


def test_recherche_par_isbn(client, catalogue):
    isbn = client.get(f"/api/livres/{catalogue['livres'][1]}").json()["isbn"]
    r = client.get("/api/livres", params={"q": isbn})
    assert r.json()["total"] == 1


def test_recherche_par_categorie(client, catalogue):
    r = client.get("/api/livres", params={"categorie_id": catalogue["categories"]["roman"]})
    assert r.json()["total"] == 2


def test_recherche_pagination(client, catalogue):
    r = client.get("/api/livres", params={"taille": 2, "page": 2})
    corps = r.json()
    assert corps["total"] == 3 and len(corps["resultats"]) == 1


def test_recherche_disponibilites(client, catalogue):
    r = client.get("/api/livres", params={"q": "Étranger"})
    livre = r.json()["resultats"][0]
    assert livre["nb_exemplaires"] == 2 and livre["nb_disponibles"] == 2


@pytest.mark.parametrize("params", [{"taille": 0}, {"taille": 101}, {"page": 0}, {"q": "x" * 101}])
def test_recherche_parametres_invalides(client, params):
    assert client.get("/api/livres", params=params).status_code == 422


# --- Catégories, auteurs, exemplaires -----------------------------------------------------------------


def test_crud_categorie(client, h):
    r = client.post("/api/categories", json={"nom": "Poésie"}, headers=h["biblio"])
    assert r.status_code == 201
    cid = r.json()["id"]
    assert client.post("/api/categories", json={"nom": "Poésie"}, headers=h["biblio"]).status_code == 409
    r = client.put(f"/api/categories/{cid}", json={"nom": "Poésie arabe"}, headers=h["biblio"])
    assert r.json()["nom"] == "Poésie arabe"
    assert any(c["nom"] == "Poésie arabe" for c in client.get("/api/categories").json())
    assert client.delete(f"/api/categories/{cid}", headers=h["biblio"]).status_code == 204


def test_categorie_utilisee_non_supprimable(client, h, catalogue):
    r = client.delete(f"/api/categories/{catalogue['categories']['roman']}", headers=h["biblio"])
    assert r.status_code == 409


def test_crud_auteur(client, h):
    r = client.post("/api/auteurs", json={"nom": "Aboul-Qacem Chebbi"}, headers=h["biblio"])
    assert r.status_code == 201
    aid = r.json()["id"]
    assert client.get("/api/auteurs", params={"q": "chebbi"}).json()[0]["id"] == aid
    r = client.put(f"/api/auteurs/{aid}", json={"nom": "Abou el Kacem Chebbi"}, headers=h["biblio"])
    assert r.status_code == 200
    assert client.delete(f"/api/auteurs/{aid}", headers=h["biblio"]).status_code == 204


def test_crud_exemplaire(client, h, catalogue):
    livre_id = catalogue["livres"][1]
    r = client.post("/api/exemplaires", json={"livre_id": livre_id, "code_barre": "EX-NEW"},
                    headers=h["biblio"])
    assert r.status_code == 201
    eid = r.json()["id"]
    assert client.post("/api/exemplaires", json={"livre_id": livre_id, "code_barre": "EX-NEW"},
                       headers=h["biblio"]).status_code == 409
    assert len(client.get("/api/exemplaires", params={"livre_id": livre_id}).json()) == 2
    r = client.patch(f"/api/exemplaires/{eid}", json={"statut": "PERDU"}, headers=h["biblio"])
    assert r.json()["statut"] == "PERDU"
    r = client.patch(f"/api/exemplaires/{eid}", json={"statut": "PRETE"}, headers=h["biblio"])
    assert r.status_code == 409
    assert client.delete(f"/api/exemplaires/{eid}", headers=h["biblio"]).status_code == 204


def test_ressources_inexistantes(client, h):
    assert client.get("/api/livres/9999").status_code == 404
    assert client.put("/api/categories/9999", json={"nom": "Xx"}, headers=h["biblio"]).status_code == 404
    assert client.put("/api/auteurs/9999", json={"nom": "Xx"}, headers=h["biblio"]).status_code == 404
    assert client.delete("/api/exemplaires/9999", headers=h["biblio"]).status_code == 404
    assert client.post("/api/exemplaires", json={"livre_id": 9999, "code_barre": "EX-Z"},
                       headers=h["biblio"]).status_code == 404
