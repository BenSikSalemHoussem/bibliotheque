"""Tests d'intégration de l'interface web (rendu serveur)."""

import pytest

from tests.conftest import COMPTES, MDP

pytestmark = pytest.mark.integration


def soumettre(client, url, data=None, **kwargs):
    """Soumet un formulaire web comme un navigateur : avec le jeton anti-CSRF de la page."""
    if "csrf_token" not in client.cookies:
        client.get("/connexion")
    return client.post(url, data={**(data or {}), "csrf_token": client.cookies.get("csrf_token", "")}, **kwargs)


def se_connecter(client, cle):
    return soumettre(client, "/connexion", {"email": COMPTES[cle][0], "mot_de_passe": MDP},
                     follow_redirects=False)


def test_page_connexion(client):
    r = client.get("/connexion")
    assert r.status_code == 200 and 'name="mot_de_passe"' in r.text


def test_connexion_reussie_redirige_et_pose_cookie(client, comptes):
    r = se_connecter(client, "adherent")
    assert r.status_code == 303 and r.headers["location"] == "/catalogue"
    assert "access_token" in r.headers["set-cookie"]


def test_connexion_echouee(client, comptes):
    r = soumettre(client, "/connexion", {"email": COMPTES["adherent"][0], "mot_de_passe": "faux"})
    assert r.status_code == 401 and "Identifiants invalides" in r.text


def test_catalogue_recherche(client, catalogue):
    r = client.get("/catalogue", params={"q": "peste"})
    assert r.status_code == 200 and "La Peste" in r.text and "L&#39;Étranger" not in r.text


def test_fiche_livre(client, catalogue):
    r = client.get(f"/livres/{catalogue['livres'][0]}")
    assert r.status_code == 200 and "EX-1-A" in r.text
    assert client.get("/livres/9999").status_code == 404


def test_parcours_adherent_emprunt_web(client, comptes, catalogue):
    se_connecter(client, "adherent")
    r = soumettre(client, f"/livres/{catalogue['livres'][1]}/emprunter", follow_redirects=True)
    assert "Demande de prêt enregistrée" in r.text
    r = soumettre(client, f"/livres/{catalogue['livres'][1]}/reserver", follow_redirects=True)
    # RM7 : l'exemplaire restant est encore disponible, la réservation est refusée.
    assert "exemplaire est disponible" in r.text
    r = client.get("/mes-prets")
    assert "DEMANDE" in r.text


def test_parcours_bibliothecaire_web(client, comptes, catalogue, h):
    pret_id = client.post("/api/prets", json={"exemplaire_id": catalogue["exemplaires"]["l2"]},
                          headers=h["adherent"]).json()["id"]
    se_connecter(client, "biblio")
    assert "table-demandes" in client.get("/gestion").text
    r = soumettre(client, f"/gestion/prets/{pret_id}/valider", follow_redirects=True)
    assert "Prêt validé" in r.text
    r = soumettre(client, f"/gestion/prets/{pret_id}/retour", follow_redirects=True)
    assert "Retour enregistré" in r.text
    r = soumettre(client, f"/gestion/prets/{pret_id}/retour", follow_redirects=True)
    assert "Transition interdite" in r.text
    assert soumettre(client, "/gestion/retards", follow_redirects=True).status_code == 200
    assert "taux d'occupation" in client.get("/tableau-de-bord").text


def test_pages_protegees_redirigent(client, comptes):
    for url in ("/mes-prets", "/gestion", "/tableau-de-bord", "/admin/audit"):
        r = client.get(url, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].startswith("/connexion")
    se_connecter(client, "adherent")
    r = client.get("/admin/audit", follow_redirects=False)
    assert r.status_code == 303 and "/catalogue" in r.headers["location"]


def test_page_audit_admin(client, comptes):
    se_connecter(client, "admin")
    r = client.get("/admin/audit")
    assert r.status_code == 200 and "CONNEXION_REUSSIE" in r.text


def test_deconnexion(client, comptes):
    se_connecter(client, "adherent")
    r = client.get("/deconnexion", follow_redirects=False)
    assert r.status_code == 303
    assert 'access_token=""' in r.headers["set-cookie"] or "Max-Age=0" in r.headers["set-cookie"]


def test_sante(client):
    assert client.get("/sante").json() == {"statut": "ok"}


def test_formulaire_sans_jeton_csrf_refuse(client, comptes):
    """V17 : un formulaire POST sans jeton anti-CSRF est refusé (403)."""
    r = client.post("/connexion", data={"email": COMPTES["adherent"][0], "mot_de_passe": MDP},
                    follow_redirects=False)
    assert r.status_code == 403


@pytest.mark.parametrize("valeur", ["catalogue", "1 OR 1=1", "x" * 40, "9" * 12])
def test_filtre_invalide_refuse(client, valeur):
    """DR6 : toute valeur invalide (courte ou longue) reçoit la même réponse 400."""
    r = client.get("/catalogue", params={"categorie_id": valeur})
    assert r.status_code == 400 and "invalide" in r.text


def test_filtre_vide_accepte(client, catalogue):
    assert client.get("/catalogue", params={"categorie_id": "", "q": ""}).status_code == 200
