"""Tests d'intégration : rôles, gestion des utilisateurs, journal d'audit, tableau de bord."""

import pytest

pytestmark = pytest.mark.integration


def test_trois_roles_droits_differencies(client, h):
    # Matrice des droits : (route, méthode) -> codes attendus par rôle
    assert client.get("/api/audit", headers=h["admin"]).status_code == 200
    assert client.get("/api/audit", headers=h["biblio"]).status_code == 403
    assert client.get("/api/audit", headers=h["adherent"]).status_code == 403
    assert client.get("/api/tableau-de-bord", headers=h["biblio"]).status_code == 200
    assert client.get("/api/tableau-de-bord", headers=h["adherent"]).status_code == 403
    assert client.get("/api/utilisateurs", headers=h["biblio"]).status_code == 200
    assert client.get("/api/utilisateurs", headers=h["adherent"]).status_code == 403
    assert client.get("/api/auth/moi", headers=h["adherent"]).json()["role"] == "ADHERENT"
    assert client.get("/api/auth/moi").status_code == 401


def test_crud_utilisateurs_par_admin(client, h):
    corps = {"email": "nouveau@bibliotech.tn", "nom": "Nouveau", "mot_de_passe": "Nouveau#2026",
             "role": "BIBLIOTHECAIRE"}
    assert client.post("/api/utilisateurs", json=corps, headers=h["biblio"]).status_code == 403
    r = client.post("/api/utilisateurs", json=corps, headers=h["admin"])
    assert r.status_code == 201
    uid = r.json()["id"]
    assert client.post("/api/utilisateurs", json=corps, headers=h["admin"]).status_code == 409
    assert client.get(f"/api/utilisateurs/{uid}", headers=h["admin"]).json()["role"] == "BIBLIOTHECAIRE"
    r = client.patch(f"/api/utilisateurs/{uid}", json={"role": "ADHERENT"}, headers=h["admin"])
    assert r.json()["role"] == "ADHERENT"
    assert client.delete(f"/api/utilisateurs/{uid}", headers=h["admin"]).status_code == 204
    assert client.get(f"/api/utilisateurs/{uid}", headers=h["admin"]).json()["actif"] is False
    r = client.post("/api/auth/connexion", json={"email": corps["email"], "mot_de_passe": corps["mot_de_passe"]})
    assert r.status_code == 401


def test_rm9_dernier_admin_protege(client, h, comptes, db):
    from app.models import Role, Utilisateur

    for u in db.query(Utilisateur).filter(Utilisateur.role == Role.ADMIN, Utilisateur.id != comptes["admin"].id):
        u.actif = False
    db.commit()
    r = client.patch(f"/api/utilisateurs/{comptes['admin'].id}", json={"role": "ADHERENT"},
                     headers=h["admin"])
    assert r.status_code == 409 and r.json()["regle"] == "RM9"


def test_inscription_adherent(client):
    r = client.post("/api/auth/inscription", json={
        "email": "lecteur@exemple.tn", "nom": "Lecteur", "mot_de_passe": "Lecteur#2026"})
    assert r.status_code == 201 and r.json()["role"] == "ADHERENT"


def test_journal_audit_trace_les_actions_sensibles(client, h, catalogue, comptes):
    client.post("/api/prets", headers=h["biblio"], json={
        "exemplaire_id": catalogue["exemplaires"]["l2"], "adherent_id": comptes["adherent"].id})
    client.post("/api/categories", json={"nom": "Théâtre"}, headers=h["biblio"])
    entrees = client.get("/api/audit", headers=h["admin"]).json()
    actions = {e["action"] for e in entrees}
    assert {"CONNEXION_REUSSIE", "PRET_DEMANDE", "PRET_VALIDATION", "CATEGORIE_CREATION"} <= actions
    validation = next(e for e in entrees if e["action"] == "PRET_VALIDATION")
    assert validation["utilisateur_id"] == comptes["biblio"].id
    assert validation["horodatage"]
    filtre = client.get("/api/audit", params={"action": "CATEGORIE_CREATION"}, headers=h["admin"]).json()
    assert len(filtre) == 1 and filtre[0]["details"] == "Théâtre"


def test_tableau_de_bord_indicateurs_et_filtres(client, h, catalogue, comptes):
    for cle in ("l1a", "l2"):
        client.post("/api/prets", headers=h["biblio"], json={
            "exemplaire_id": catalogue["exemplaires"][cle], "adherent_id": comptes["adherent"].id})
    ind = client.get("/api/tableau-de-bord", headers=h["biblio"]).json()
    assert ind["prets_total"] == 2
    assert ind["prets_par_statut"]["EN_COURS"] == 2
    assert ind["exemplaires_total"] == 4 and ind["exemplaires_pretes"] == 2
    assert ind["taux_occupation"] == 50.0
    assert len(ind["top_livres"]) == 2

    roman = client.get("/api/tableau-de-bord", params={"categorie_id": catalogue["categories"]["roman"]},
                       headers=h["biblio"]).json()
    assert roman["prets_total"] == 1 and roman["exemplaires_total"] == 3

    futur = client.get("/api/tableau-de-bord", params={"debut": "2099-01-01"}, headers=h["biblio"]).json()
    assert futur["prets_total"] == 0
