"""Tests de sécurité : un test de confirmation par faille du catalogue V01..V16.

Le résultat attendu est toujours le COMPORTEMENT SÛR. Sur la version 1.0 (vulnérable),
ces tests échouent : chaque échec prouve une faille. Sur la version 2.0, ils passent :
c'est le test de confirmation (ISTQB) de chaque correction.
Voir docs/03_catalogue_vulnerabilites.md.
"""

import re
from datetime import datetime, timedelta

import jwt
import pytest

from app import config
from app.models import JournalAudit, Utilisateur
from tests.conftest import COMPTES, MDP

pytestmark = pytest.mark.securite


# --- A03 Injection ---------------------------------------------------------------------------------


def test_s01_injection_sql_union_ne_fuit_pas_les_comptes(client, comptes, catalogue):
    """V01 : la recherche ne doit pas exécuter le SQL saisi par l'utilisateur."""
    charge = "zzz') UNION SELECT id, email, mot_de_passe_hash, 0 FROM utilisateurs --"
    r = client.get("/api/livres", params={"q": charge})
    assert "@bibliotech.tn" not in r.text
    assert r.status_code == 200 and r.json()["total"] == 0


def test_s01b_injection_sql_tautologie(client, catalogue):
    """V01 : « ') OR 1=1 -- » ne doit pas renvoyer tout le catalogue."""
    r = client.get("/api/livres", params={"q": "x') OR 1=1 --"})
    assert r.status_code == 200 and r.json()["total"] == 0


def test_s02_xss_reflechi_echappe(client):
    """V02 : le texte recherché est affiché, jamais exécuté."""
    r = client.get("/catalogue", params={"q": "<script>alert(1)</script>"})
    assert "<script>alert(1)</script>" not in r.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in r.text


# --- A01 Contrôle d'accès ----------------------------------------------------------------------------


def test_s03_idor_pret_d_un_autre_adherent(client, h, catalogue):
    """V04 : un adhérent ne lit pas le prêt d'un autre adhérent."""
    r = client.post("/api/prets", json={"exemplaire_id": catalogue["exemplaires"]["l2"]},
                    headers=h["adherent"])
    pret_id = r.json()["id"]
    r = client.get(f"/api/prets/{pret_id}", headers=h["adherent2"])
    assert r.status_code in (403, 404)


def test_s04_suppression_livre_reservee_au_personnel(client, h, catalogue):
    """V05 : un adhérent ne peut pas supprimer un livre du catalogue."""
    r = client.delete(f"/api/livres/{catalogue['livres'][0]}", headers=h["adherent"])
    assert r.status_code == 403
    assert client.get(f"/api/livres/{catalogue['livres'][0]}").status_code == 200


def test_s05_affectation_de_masse_role(client):
    """V15 : l'inscription publique ne permet pas de choisir le rôle ADMIN."""
    r = client.post("/api/auth/inscription", json={
        "email": "pirate@exemple.tn", "nom": "Pirate", "mot_de_passe": "Pirate#2026x", "role": "ADMIN"})
    assert r.status_code in (201, 422)
    if r.status_code == 201:
        assert r.json()["role"] == "ADHERENT"


# --- A02 Défaillances cryptographiques ---------------------------------------------------------------


def test_s06_hachage_mots_de_passe_robuste(db, comptes):
    """V06 : pas de MD5 ; hachage lent et salé (deux mots de passe identiques -> hash différents)."""
    h1 = db.get(Utilisateur, comptes["adherent"].id).mot_de_passe_hash
    h2 = db.get(Utilisateur, comptes["adherent2"].id).mot_de_passe_hash
    assert not re.fullmatch(r"[0-9a-f]{32}", h1), "empreinte MD5 détectée"
    assert h1 != h2, "pas de sel : même mot de passe -> même hash"


@pytest.mark.filterwarnings("ignore::Warning")  # clés volontairement trop courtes (attaque simulée)
def test_s07_secret_jwt_non_devinable(client, comptes):
    """V07 : un jeton signé avec un secret faible connu doit être refusé."""
    assert len(config.SECRET_KEY) >= 32
    for secret in ("secret123", "secret", "changeme"):
        faux = jwt.encode({"sub": str(comptes["admin"].id), "role": "ADMIN",
                           "exp": datetime.utcnow() + timedelta(hours=1)}, secret, algorithm="HS256")
        faux = faux.decode() if isinstance(faux, bytes) else faux
        r = client.get("/api/audit", headers={"Authorization": f"Bearer {faux}"})
        assert r.status_code == 401, f"jeton forgé avec '{secret}' accepté"


def test_s07b_mot_de_passe_admin_par_defaut_inutilisable(client):
    """V07 : le compte admin initial n'utilise pas un mot de passe écrit dans le code."""
    r = client.post("/api/auth/connexion", json={"email": "admin@bibliotech.tn", "mot_de_passe": "admin123"})
    assert r.status_code == 401


def test_s07c_duree_de_vie_du_jeton_limitee(client, comptes):
    """V07 : un jeton de session ne doit pas rester valable des semaines."""
    r = client.post("/api/auth/connexion", json={"email": COMPTES["adherent"][0], "mot_de_passe": MDP})
    charge = jwt.decode(r.json()["access_token"], options={"verify_signature": False})
    duree = charge["exp"] - datetime.utcnow().timestamp()
    assert duree <= 2 * 3600 + 60


# --- A07 Identification et authentification -----------------------------------------------------------


def test_s08_blocage_apres_echecs_repetes(client, comptes):
    """V08 : après 5 échecs, le compte est bloqué (même avec le bon mot de passe)."""
    email = COMPTES["adherent"][0]
    for _ in range(5):
        client.post("/api/auth/connexion", json={"email": email, "mot_de_passe": "mauvais"})
    r = client.post("/api/auth/connexion", json={"email": email, "mot_de_passe": MDP})
    assert r.status_code in (401, 429)
    assert r.status_code == 429 or "bloqu" in r.text.lower()


def test_s09_politique_mot_de_passe(client):
    """V16 : un mot de passe trop faible est refusé à l'inscription."""
    for faible in ("1", "123456", "motdepasse"):
        r = client.post("/api/auth/inscription", json={
            "email": f"faible{len(faible)}@exemple.tn", "nom": "Faible", "mot_de_passe": faible})
        assert r.status_code == 422, f"mot de passe '{faible}' accepté"


# --- A05 Mauvaise configuration de sécurité --------------------------------------------------------------


@pytest.mark.parametrize("url", ["/catalogue", "/api/livres", "/connexion"])
def test_s10_entetes_de_securite(client, url):
    """V09 : en-têtes de protection présents sur toutes les réponses."""
    r = client.get(url)
    assert "default-src 'self'" in r.headers.get("content-security-policy", "")
    assert r.headers.get("x-frame-options") == "DENY"
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert r.headers.get("referrer-policy")


def test_s11_cookie_de_session_protege(client, comptes):
    """V10 : cookie de session HttpOnly + SameSite."""
    client.get("/connexion")  # récupère le jeton anti-CSRF (V17), comme un navigateur
    r = client.post("/connexion", data={"email": COMPTES["adherent"][0], "mot_de_passe": MDP,
                                        "csrf_token": client.cookies.get("csrf_token", "")},
                    follow_redirects=False)
    cookie = next(c for c in r.headers.get_list("set-cookie") if c.startswith("access_token")).lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie or "samesite=strict" in cookie


def test_s12_pas_de_trace_technique(client_sans_exceptions, catalogue):
    """V11 : une entrée inattendue ne doit jamais afficher une trace Python ou SQL."""
    for q in ("'", "\"", "%')--"):
        r = client_sans_exceptions.get("/api/livres", params={"q": q})
        assert "Traceback" not in r.text and "sqlite3" not in r.text.lower()
        assert r.status_code == 200


def test_s12b_erreur_interne_generique(client_sans_exceptions, monkeypatch):
    """V11 : une erreur interne renvoie un message générique, sans détail technique."""
    from app.services import catalogue as service

    def panne(*args, **kwargs):
        raise RuntimeError("détail interne secret: /etc/passwd")

    monkeypatch.setattr(service, "rechercher_livres", panne)
    r = client_sans_exceptions.get("/api/livres")
    assert r.status_code == 500
    assert "secret" not in r.text and "Traceback" not in r.text


# --- A09 Journalisation ------------------------------------------------------------------------------------


def test_s13_echec_de_connexion_journalise(client, comptes, db):
    """V13 : les tentatives de connexion échouées sont tracées dans le journal d'audit."""
    client.post("/api/auth/connexion", json={"email": COMPTES["adherent"][0], "mot_de_passe": "mauvais"})
    db.expire_all()
    actions = [e.action for e in db.query(JournalAudit).all()]
    assert "CONNEXION_ECHEC" in actions


# --- A08/A10 Intégration avec le service externe -------------------------------------------------------------


def test_s14_appel_externe_securise(monkeypatch):
    """V14 : appel au service tiers avec vérification TLS et délai maximum."""
    from app.integrations import openlibrary

    appels = {}

    class Reponse:
        status_code = 200

        def json(self):
            return {"title": "L'Étranger"}

        def raise_for_status(self):
            return None

    def faux_get(url, **kwargs):
        appels.update(kwargs)
        return Reponse()

    monkeypatch.setattr(openlibrary.requests, "get", faux_get)
    openlibrary.chercher_par_isbn("9782070360024")
    assert appels.get("verify", True) is not False
    assert appels.get("timeout") is not None


# --- A01 Falsification de requête inter-sites (faille découverte par ZAP sur la v1.0) ---------------


def test_s15_csrf_formulaire_sans_jeton_refuse(client, comptes):
    """V17 : un site tiers ne peut pas soumettre un formulaire à la place de l'utilisateur."""
    r = client.post("/connexion", data={"email": COMPTES["adherent"][0], "mot_de_passe": MDP},
                    follow_redirects=False)
    assert r.status_code == 403


def test_s15b_csrf_jeton_falsifie_refuse(client, comptes):
    client.get("/connexion")
    r = client.post("/connexion", data={"email": COMPTES["adherent"][0], "mot_de_passe": MDP,
                                        "csrf_token": "jeton-invente"}, follow_redirects=False)
    assert r.status_code == 403


def test_s15c_cookie_csrf_protege(client):
    r = client.get("/connexion")
    cookie = next(c for c in r.headers.get_list("set-cookie") if c.startswith("csrf_token")).lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
