"""Tests d'intégration du workflow de prêt et des règles RM1 à RM8."""

from datetime import date, timedelta

import pytest

from app.models import Exemplaire, Penalite, Pret, StatutExemplaire, StatutPret
from app.services import prets as service

pytestmark = pytest.mark.integration


def demander(client, h, exemplaire_id, qui="adherent"):
    return client.post("/api/prets", json={"exemplaire_id": exemplaire_id}, headers=h[qui])


def test_workflow_complet_demande_validation_retour(client, h, catalogue, db):
    ex = catalogue["exemplaires"]["l1a"]
    r = demander(client, h, ex)
    assert r.status_code == 201 and r.json()["statut"] == "DEMANDE"
    pret_id = r.json()["id"]

    r = client.post(f"/api/prets/{pret_id}/valider", headers=h["biblio"])
    assert r.status_code == 200
    pret = r.json()
    assert pret["statut"] == "EN_COURS"
    assert pret["date_echeance"] == (date.today() + timedelta(days=14)).isoformat()
    db.expire_all()  # relire l'état réel en base (et non le cache de la session)
    assert db.get(Exemplaire, ex).statut == StatutExemplaire.PRETE

    r = client.post(f"/api/prets/{pret_id}/retour", headers=h["biblio"])
    assert r.json()["statut"] == "RENDU"
    db.expire_all()
    assert db.get(Exemplaire, ex).statut == StatutExemplaire.DISPONIBLE


def test_pret_direct_par_le_personnel(client, h, catalogue, comptes):
    r = client.post("/api/prets", headers=h["biblio"], json={
        "exemplaire_id": catalogue["exemplaires"]["l2"], "adherent_id": comptes["adherent"].id})
    assert r.status_code == 201 and r.json()["statut"] == "EN_COURS"


def test_personnel_doit_indiquer_adherent(client, h, catalogue):
    r = client.post("/api/prets", json={"exemplaire_id": catalogue["exemplaires"]["l2"]},
                    headers=h["biblio"])
    assert r.status_code == 409


def test_rm1_quota_de_trois_prets(client, h, catalogue, db):
    for cle in ("l1a", "l2", "l3"):
        assert demander(client, h, catalogue["exemplaires"][cle]).status_code == 201
    r = demander(client, h, catalogue["exemplaires"]["l1b"])
    assert r.status_code == 409 and r.json()["regle"] == "RM1"


def test_rm2_retard_bloque_nouvel_emprunt(client, h, catalogue, comptes, db):
    r = client.post("/api/prets", headers=h["biblio"], json={
        "exemplaire_id": catalogue["exemplaires"]["l1a"], "adherent_id": comptes["adherent"].id})
    pret_id = r.json()["id"]
    service.marquer_retards(db, comptes["biblio"], jour=date.today() + timedelta(days=15))
    db.expire_all()
    assert db.get(Pret, pret_id).statut == StatutPret.EN_RETARD
    r = demander(client, h, catalogue["exemplaires"]["l2"])
    assert r.status_code == 409 and r.json()["regle"] == "RM2"


def test_rm2_et_rm5_penalite_puis_paiement(client, h, catalogue, comptes, db):
    r = client.post("/api/prets", headers=h["biblio"], json={
        "exemplaire_id": catalogue["exemplaires"]["l1a"], "adherent_id": comptes["adherent"].id})
    pret_id = r.json()["id"]
    service.retourner_pret(db, pret_id, comptes["biblio"], jour=date.today() + timedelta(days=17))
    penalite = db.query(Penalite).filter_by(pret_id=pret_id).one()
    assert penalite.montant == 1.5  # 3 jours de retard x 0,5 DT

    r = demander(client, h, catalogue["exemplaires"]["l2"])
    assert r.status_code == 409 and r.json()["regle"] == "RM2"

    mes_penalites = client.get("/api/penalites", headers=h["adherent"]).json()
    assert [p["montant"] for p in mes_penalites] == [1.5]
    assert client.post(f"/api/penalites/{penalite.id}/payer", headers=h["biblio"]).status_code == 200
    assert client.post(f"/api/penalites/{penalite.id}/payer", headers=h["biblio"]).status_code == 409
    assert demander(client, h, catalogue["exemplaires"]["l2"]).status_code == 201


def test_rm3_exemplaire_non_disponible(client, h, catalogue):
    ex = catalogue["exemplaires"]["l2"]
    assert demander(client, h, ex).status_code == 201
    r = demander(client, h, ex, "adherent2")
    assert r.status_code == 409 and r.json()["regle"] == "RM3"


def test_rm3_validation_si_exemplaire_deja_prete(client, h, catalogue, comptes, db):
    ex = catalogue["exemplaires"]["l2"]
    pret_id = demander(client, h, ex).json()["id"]
    db.expire_all()
    db.get(Exemplaire, ex).statut = StatutExemplaire.PERDU
    db.commit()
    r = client.post(f"/api/prets/{pret_id}/valider", headers=h["biblio"])
    assert r.status_code == 409 and r.json()["regle"] == "RM3"


def test_rm4_une_seule_prolongation(client, h, catalogue, comptes):
    r = client.post("/api/prets", headers=h["biblio"], json={
        "exemplaire_id": catalogue["exemplaires"]["l2"], "adherent_id": comptes["adherent"].id})
    pret = r.json()
    r = client.post(f"/api/prets/{pret['id']}/prolonger", headers=h["adherent"])
    assert r.status_code == 200
    attendu = date.fromisoformat(pret["date_echeance"]) + timedelta(days=14)
    assert r.json()["date_echeance"] == attendu.isoformat()
    r = client.post(f"/api/prets/{pret['id']}/prolonger", headers=h["adherent"])
    assert r.status_code == 409 and r.json()["regle"] == "RM4"


def test_rm4_prolongation_refusee_si_reserve(client, h, catalogue, comptes):
    r = client.post("/api/prets", headers=h["biblio"], json={
        "exemplaire_id": catalogue["exemplaires"]["l2"], "adherent_id": comptes["adherent"].id})
    pret_id = r.json()["id"]
    r = client.post("/api/reservations", json={"livre_id": catalogue["livres"][1]},
                    headers=h["adherent2"])
    assert r.status_code == 201
    r = client.post(f"/api/prets/{pret_id}/prolonger", headers=h["adherent"])
    assert r.status_code == 409 and r.json()["regle"] == "RM4"


def test_prolongation_pret_d_un_autre_interdite(client, h, catalogue, comptes):
    r = client.post("/api/prets", headers=h["biblio"], json={
        "exemplaire_id": catalogue["exemplaires"]["l2"], "adherent_id": comptes["adherent"].id})
    r = client.post(f"/api/prets/{r.json()['id']}/prolonger", headers=h["adherent2"])
    assert r.status_code == 403


def test_rm7_reservation_impossible_si_disponible(client, h, catalogue):
    r = client.post("/api/reservations", json={"livre_id": catalogue["livres"][0]},
                    headers=h["adherent"])
    assert r.status_code == 409 and r.json()["regle"] == "RM7"


def test_rm7_reservation_unique_et_file_d_attente(client, h, catalogue, comptes):
    livre = catalogue["livres"][1]
    r = client.post("/api/prets", headers=h["biblio"], json={
        "exemplaire_id": catalogue["exemplaires"]["l2"], "adherent_id": comptes["adherent"].id})
    pret_id = r.json()["id"]
    r = client.post("/api/reservations", json={"livre_id": livre}, headers=h["adherent2"])
    assert r.status_code == 201 and r.json()["statut"] == "EN_ATTENTE"
    res_id = r.json()["id"]
    r = client.post("/api/reservations", json={"livre_id": livre}, headers=h["adherent2"])
    assert r.status_code == 409 and r.json()["regle"] == "RM7"

    client.post(f"/api/prets/{pret_id}/retour", headers=h["biblio"])
    mes = client.get("/api/reservations", headers=h["adherent2"]).json()
    assert [(m["id"], m["statut"]) for m in mes] == [(res_id, "DISPONIBLE")]

    # L'adhérent2 emprunte : sa réservation est honorée.
    r = client.post("/api/prets", headers=h["biblio"], json={
        "exemplaire_id": catalogue["exemplaires"]["l2"], "adherent_id": comptes["adherent2"].id})
    assert r.status_code == 201
    assert client.get("/api/reservations", headers=h["adherent2"]).json()[0]["statut"] == "HONOREE"


def test_annulation_reservation(client, h, catalogue, comptes):
    client.post("/api/prets", headers=h["biblio"], json={
        "exemplaire_id": catalogue["exemplaires"]["l2"], "adherent_id": comptes["adherent"].id})
    res = client.post("/api/reservations", json={"livre_id": catalogue["livres"][1]},
                      headers=h["adherent2"]).json()
    assert client.post(f"/api/reservations/{res['id']}/annuler", headers=h["adherent"]).status_code == 403
    r = client.post(f"/api/reservations/{res['id']}/annuler", headers=h["adherent2"])
    assert r.json()["statut"] == "ANNULEE"
    r = client.post(f"/api/reservations/{res['id']}/annuler", headers=h["adherent2"])
    assert r.status_code == 409 and r.json()["regle"] == "RM8"


def test_rm8_retour_d_une_demande_interdit(client, h, catalogue):
    pret_id = demander(client, h, catalogue["exemplaires"]["l2"]).json()["id"]
    r = client.post(f"/api/prets/{pret_id}/retour", headers=h["biblio"])
    assert r.status_code == 409 and r.json()["regle"] == "RM8"


def test_rm8_annulation_puis_validation_interdite(client, h, catalogue):
    pret_id = demander(client, h, catalogue["exemplaires"]["l2"]).json()["id"]
    assert client.post(f"/api/prets/{pret_id}/annuler", headers=h["adherent"]).json()["statut"] == "ANNULE"
    r = client.post(f"/api/prets/{pret_id}/valider", headers=h["biblio"])
    assert r.status_code == 409 and r.json()["regle"] == "RM8"


def test_marquer_retards_via_api(client, h, catalogue, comptes, db):
    r = client.post("/api/prets", headers=h["biblio"], json={
        "exemplaire_id": catalogue["exemplaires"]["l2"], "adherent_id": comptes["adherent"].id})
    pret = db.get(Pret, r.json()["id"])
    pret.date_echeance = date.today() - timedelta(days=1)
    db.commit()
    r = client.post("/api/prets/retards", headers=h["biblio"])
    assert r.json() == {"prets_passes_en_retard": 1}
    assert client.post("/api/prets/retards", headers=h["adherent"]).status_code == 403


def test_adherent_ne_voit_que_ses_prets(client, h, catalogue):
    demander(client, h, catalogue["exemplaires"]["l1a"], "adherent")
    demander(client, h, catalogue["exemplaires"]["l2"], "adherent2")
    assert len(client.get("/api/prets", headers=h["adherent"]).json()) == 1
    assert len(client.get("/api/prets", headers=h["biblio"]).json()) == 2
    assert len(client.get("/api/prets", params={"statut": "DEMANDE"}, headers=h["biblio"]).json()) == 2


def test_proprietaire_lit_son_pret(client, h, catalogue):
    pret_id = demander(client, h, catalogue["exemplaires"]["l2"]).json()["id"]
    assert client.get(f"/api/prets/{pret_id}", headers=h["adherent"]).status_code == 200
    assert client.get(f"/api/prets/{pret_id}", headers=h["biblio"]).status_code == 200
    assert client.get("/api/prets/9999", headers=h["biblio"]).status_code == 404
