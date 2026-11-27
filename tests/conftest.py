"""Fixtures partagées : base SQLite temporaire, client HTTP, comptes par rôle, données."""

import os

# Paramètres de test (lus par la version sécurisée ; sans effet sur la v1).
os.environ.setdefault("PBKDF2_ITERATIONS", "1000")
os.environ.setdefault("SECRET_KEY", "cle-de-test-uniquement-0123456789abcdef0123456789")
os.environ.setdefault("ADMIN_PASSWORD", "Admin#Test2026")

import pytest
from fastapi.testclient import TestClient

from app import database
from app.main import app
from app.models import Auteur, Categorie, Exemplaire, Livre, Role, Utilisateur
from app.securite import hacher_mot_de_passe
from app.services.regles import calculer_cle_isbn13

MDP = "MotDePasse#2026"

COMPTES = {
    "admin": ("admin.test@bibliotech.tn", Role.ADMIN),
    "biblio": ("biblio.test@bibliotech.tn", Role.BIBLIOTHECAIRE),
    "adherent": ("adherent.test@bibliotech.tn", Role.ADHERENT),
    "adherent2": ("adherent2.test@bibliotech.tn", Role.ADHERENT),
}


@pytest.fixture
def url_base(tmp_path):
    return f"sqlite:///{tmp_path / 'test.db'}"


@pytest.fixture
def client(url_base):
    database.configurer(url_base)
    database.init_db()
    with TestClient(app) as c:
        yield c
    database.Base.metadata.drop_all(bind=database.engine)
    database.engine.dispose()


@pytest.fixture
def client_sans_exceptions(client):
    """Client qui renvoie la vraie réponse 500 au lieu de lever l'exception."""
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def db(client):
    session = database.SessionLocal()
    yield session
    session.close()


@pytest.fixture
def comptes(db) -> dict[str, Utilisateur]:
    resultat = {}
    for cle, (email, role) in COMPTES.items():
        u = Utilisateur(email=email, nom=cle.capitalize(), role=role,
                        mot_de_passe_hash=hacher_mot_de_passe(MDP))
        db.add(u)
        resultat[cle] = u
    db.commit()
    return resultat


def connecter(client: TestClient, email: str, mdp: str = MDP) -> dict[str, str]:
    r = client.post("/api/auth/connexion", json={"email": email, "mot_de_passe": mdp})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def h(client, comptes) -> dict[str, dict[str, str]]:
    """En-têtes d'authentification par rôle : h['admin'], h['biblio'], h['adherent']..."""
    return {cle: connecter(client, email) for cle, (email, _) in COMPTES.items()}


@pytest.fixture
def catalogue(db) -> dict:
    """Deux catégories, deux auteurs, trois livres ; le livre 1 a 2 exemplaires."""
    roman, info = Categorie(nom="Roman"), Categorie(nom="Informatique")
    camus, knuth = Auteur(nom="Albert Camus"), Auteur(nom="Donald Knuth")
    livres = [
        Livre(isbn=calculer_cle_isbn13("978207036002"), titre="L'Étranger", annee=1942,
              categorie=roman, auteurs=[camus]),
        Livre(isbn=calculer_cle_isbn13("978020189683"), titre="The Art of Computer Programming",
              annee=1968, categorie=info, auteurs=[knuth]),
        Livre(isbn=calculer_cle_isbn13("978207036025"), titre="La Peste", annee=1947,
              categorie=roman, auteurs=[camus]),
    ]
    livres[0].exemplaires = [Exemplaire(code_barre="EX-1-A"), Exemplaire(code_barre="EX-1-B")]
    livres[1].exemplaires = [Exemplaire(code_barre="EX-2-A")]
    livres[2].exemplaires = [Exemplaire(code_barre="EX-3-A")]
    db.add_all(livres)
    db.commit()
    return {
        "categories": {"roman": roman.id, "info": info.id},
        "auteurs": {"camus": camus.id, "knuth": knuth.id},
        "livres": [livre.id for livre in livres],
        "exemplaires": {
            "l1a": livres[0].exemplaires[0].id,
            "l1b": livres[0].exemplaires[1].id,
            "l2": livres[1].exemplaires[0].id,
            "l3": livres[2].exemplaires[0].id,
        },
    }
