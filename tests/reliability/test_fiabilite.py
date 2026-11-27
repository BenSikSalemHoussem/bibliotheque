"""Tests de fiabilité (ISO 25010 : maturité, tolérance aux pannes, récupérabilité).

F01-F03 vérifient l'atomicité et la concurrence (défaut Q02 de la v1),
F04 la tolérance à la panne du service tiers (Q03 / V14),
F05-F07 la récupérabilité et la robustesse.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import database
from app.main import app
from app.models import Exemplaire, Livre, Pret, StatutExemplaire, StatutPret
from app.services import prets as service
from tests.conftest import connecter

pytestmark = pytest.mark.fiabilite


class PanneSimulee(RuntimeError):
    pass


def _panne(*args, **kwargs):
    raise PanneSimulee("panne au milieu de la transaction")


def test_f01_validation_atomique_en_cas_de_panne(client, h, catalogue, comptes, monkeypatch):
    """Une panne pendant la validation ne doit laisser ni prêt EN_COURS ni exemplaire incohérent."""
    ex = catalogue["exemplaires"]["l2"]
    pret_id = client.post("/api/prets", json={"exemplaire_id": ex}, headers=h["adherent"]).json()["id"]

    monkeypatch.setattr(service, "journaliser", _panne)
    with database.SessionLocal() as db:
        with pytest.raises(PanneSimulee):
            service.valider_pret(db, pret_id, comptes["biblio"])

    with database.SessionLocal() as db:
        pret, exemplaire = db.get(Pret, pret_id), db.get(Exemplaire, ex)
        etat = (pret.statut, exemplaire.statut)
    assert etat == (StatutPret.DEMANDE, StatutExemplaire.DISPONIBLE), f"état incohérent : {etat}"


def test_f02_retour_atomique_en_cas_de_panne(client, h, catalogue, comptes, monkeypatch):
    ex = catalogue["exemplaires"]["l2"]
    pret_id = client.post("/api/prets", headers=h["biblio"], json={
        "exemplaire_id": ex, "adherent_id": comptes["adherent"].id}).json()["id"]

    monkeypatch.setattr(service, "journaliser", _panne)
    with database.SessionLocal() as db:
        with pytest.raises(PanneSimulee):
            service.retourner_pret(db, pret_id, comptes["biblio"])

    with database.SessionLocal() as db:
        etat = (db.get(Pret, pret_id).statut, db.get(Exemplaire, ex).statut)
    assert etat == (StatutPret.EN_COURS, StatutExemplaire.PRETE), f"état incohérent : {etat}"


def test_f03_double_validation_concurrente(client, h, catalogue, comptes, db):
    """Deux bibliothécaires valident en même temps deux demandes sur le même exemplaire.

    La session B a lu l'exemplaire (DISPONIBLE) avant que A ne le prête : c'est
    l'entrelacement typique d'une situation de concurrence. Un seul prêt doit aboutir.
    """
    ex = catalogue["exemplaires"]["l2"]
    p1 = Pret(exemplaire_id=ex, adherent_id=comptes["adherent"].id, statut=StatutPret.DEMANDE)
    p2 = Pret(exemplaire_id=ex, adherent_id=comptes["adherent2"].id, statut=StatutPret.DEMANDE)
    db.add_all([p1, p2])
    db.commit()

    session_a, session_b = database.SessionLocal(), database.SessionLocal()
    try:
        lus_par_b = (session_b.get(Pret, p2.id), session_b.get(Exemplaire, ex))  # lecture « périmée »
        assert lus_par_b[1].statut == StatutExemplaire.DISPONIBLE
        service.valider_pret(session_a, p1.id, comptes["biblio"])
        try:
            service.valider_pret(session_b, p2.id, comptes["biblio"])
        except Exception:  # noqa: BLE001  refus attendu (RM3)
            session_b.rollback()
    finally:
        session_a.close()
        session_b.close()

    with database.SessionLocal() as verif:
        en_cours = verif.scalars(select(Pret).where(Pret.exemplaire_id == ex,
                                                    Pret.statut == StatutPret.EN_COURS)).all()
    assert len(en_cours) == 1, f"{len(en_cours)} prêts actifs sur le même exemplaire"


def test_f04_service_externe_en_panne(client, h, monkeypatch):
    """Open Library injoignable : réponse 503 explicite, pas de blocage ni de 404 trompeur."""
    import requests

    from app.integrations import openlibrary

    def injoignable(*args, **kwargs):
        raise requests.exceptions.ConnectionError("réseau coupé")

    monkeypatch.setattr(openlibrary.requests, "get", injoignable)
    r = client.get("/api/openlibrary/9782070360024", headers=h["biblio"])
    assert r.status_code == 503
    assert client.get("/sante").status_code == 200  # l'application reste disponible


def test_f05_donnees_persistantes_apres_redemarrage(client, h, catalogue, url_base):
    """Récupérabilité : après arrêt/redémarrage de l'application, les données sont intactes."""
    r = client.post("/api/categories", json={"nom": "Avant redémarrage"}, headers=h["biblio"])
    assert r.status_code == 201
    database.engine.dispose()
    database.configurer(url_base)
    with TestClient(app) as nouveau:
        noms = [c["nom"] for c in nouveau.get("/api/categories").json()]
        assert "Avant redémarrage" in noms
        assert nouveau.get(f"/api/livres/{catalogue['livres'][0]}").status_code == 200
        connecter(nouveau, "biblio.test@bibliotech.tn")


def test_f06_retour_idempotent(client, h, catalogue, comptes, db):
    """Un double clic sur « Enregistrer le retour » ne crée ni double pénalité ni erreur 500."""
    pret_id = client.post("/api/prets", headers=h["biblio"], json={
        "exemplaire_id": catalogue["exemplaires"]["l2"], "adherent_id": comptes["adherent"].id}).json()["id"]
    assert client.post(f"/api/prets/{pret_id}/retour", headers=h["biblio"]).status_code == 200
    r = client.post(f"/api/prets/{pret_id}/retour", headers=h["biblio"])
    assert r.status_code == 409


@pytest.mark.parametrize(
    "contenu, type_",
    [("{pas du json", "application/json"), ("", "application/json"), ("x" * 100_000, "text/plain")],
)
def test_f07_entrees_malformees(client, h, contenu, type_):
    """Robustesse : une requête malformée produit une erreur 4xx, jamais un plantage."""
    r = client.post("/api/livres", content=contenu, headers={**h["biblio"], "Content-Type": type_})
    assert 400 <= r.status_code < 500


def test_f08_rollback_apres_erreur_d_integrite(client, h, db):
    """Après une violation d'unicité, la session reste utilisable (pas de transaction bloquée)."""
    assert client.post("/api/categories", json={"nom": "Unique"}, headers=h["biblio"]).status_code == 201
    assert client.post("/api/categories", json={"nom": "Unique"}, headers=h["biblio"]).status_code == 409
    assert client.post("/api/categories", json={"nom": "Autre"}, headers=h["biblio"]).status_code == 201
    assert db.scalar(select(Livre).limit(1)) is None


@pytest.mark.parametrize("url", ["/api/livres", "/catalogue"])
def test_f09_numero_de_page_demesure(client_sans_exceptions, url):
    """DR5 (alerte ZAP « Integer Overflow ») : un numéro de page énorme donne une erreur 4xx, pas un 500."""
    r = client_sans_exceptions.get(url, params={"page": "6" * 40})
    assert 400 <= r.status_code < 500
