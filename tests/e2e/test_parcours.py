"""Tests E2E : parcours utilisateurs réels dans Chromium, Firefox et WebKit (Safari).

Couvre l'aptitude fonctionnelle, la facilité d'utilisation (parcours + accessibilité)
et la compatibilité (3 moteurs de navigateur).
"""

import json

import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import expect

from tests.e2e.conftest import DOSSIER_RAPPORT

pytestmark = pytest.mark.e2e

MDP_ADHERENT = "Adherent#2026"
MDP_BIBLIO = "Biblio#2026"
# Chaque navigateur utilise son propre adhérent et son propre livre (pas d'interférence).
JEU = {"chromium": (11, 401), "firefox": (12, 402), "webkit": (13, 403)}


def connexion(page, email, mdp):
    page.goto("/connexion")
    page.get_by_label("Adresse e-mail").fill(email)
    page.get_by_label("Mot de passe").fill(mdp)
    page.get_by_role("button", name="Se connecter").click()
    expect(page.get_by_role("link", name="Déconnexion")).to_be_visible()


def test_e01_connexion_refusee_message_clair(page, capture):
    page.goto("/connexion")
    page.get_by_label("Adresse e-mail").fill("adherent1@bibliotech.tn")
    page.get_by_label("Mot de passe").fill("mauvais")
    page.get_by_role("button", name="Se connecter").click()
    expect(page.get_by_role("alert")).to_contain_text("Identifiants invalides")
    capture("e01_connexion_refusee")


def test_e02_recherche_catalogue(page, capture):
    page.goto("/catalogue")
    page.get_by_label("Titre ou ISBN").fill("(250)")
    page.get_by_role("button", name="Rechercher").click()
    expect(page.locator("#nb-resultats")).to_have_text("1")
    expect(page.get_by_role("link", name="(250)")).to_be_visible()
    capture("e02_recherche")


def test_e03_parcours_emprunt_complet(page, capture):
    """Adhérent : recherche -> fiche -> demande ; bibliothécaire : validation -> retour."""
    num_adherent, num_livre = JEU[page.nom_navigateur]
    connexion(page, f"adherent{num_adherent}@bibliotech.tn", MDP_ADHERENT)
    page.goto(f"/catalogue?q=({num_livre})")
    page.get_by_role("link", name=f"({num_livre})").click()
    titre = page.get_by_role("heading", level=1).inner_text()
    page.get_by_role("button", name="Demander un prêt").click()
    expect(page.get_by_role("status")).to_contain_text("Demande de prêt enregistrée")
    page.get_by_role("link", name="Mes prêts").click()
    ligne = page.locator("#table-prets tr", has_text=titre)
    expect(ligne).to_contain_text("DEMANDE")
    capture("e03a_demande_adherent")
    page.get_by_role("link", name="Déconnexion").click()

    connexion(page, "biblio@bibliotech.tn", MDP_BIBLIO)
    page.goto("/gestion")
    page.locator("#table-demandes tr", has_text=titre).get_by_role("button", name="Valider").click()
    expect(page.get_by_role("status")).to_contain_text("Prêt validé")
    page.locator("#table-en-cours tr", has_text=titre).get_by_role(
        "button", name="Enregistrer le retour").click()
    expect(page.get_by_role("status")).to_contain_text("Retour enregistré")
    capture("e03b_validation_retour_bibliothecaire")


def test_e04_tableau_de_bord_et_filtres(page, capture):
    connexion(page, "biblio@bibliotech.tn", MDP_BIBLIO)
    page.goto("/tableau-de-bord")
    total = int(page.locator("#ind-prets").inner_text())
    assert total > 0
    page.get_by_label("Du").fill("2099-01-01")
    page.get_by_role("button", name="Filtrer").click()
    expect(page.locator("#ind-prets")).to_have_text("0")
    capture("e04_tableau_de_bord")


def test_e05_controle_acces_interface(page):
    connexion(page, "adherent1@bibliotech.tn", MDP_ADHERENT)
    expect(page.get_by_role("link", name="Tableau de bord")).to_have_count(0)
    page.goto("/admin/audit")
    expect(page.get_by_role("alert")).to_contain_text("Accès refusé")


def test_e06_affichage_mobile(navigateur, base_url, capture):
    contexte = navigateur.new_context(base_url=base_url, viewport={"width": 390, "height": 844})
    p = contexte.new_page()
    p.goto("/catalogue")
    expect(p.get_by_role("link", name="Catalogue")).to_be_visible()
    largeur = p.evaluate("document.documentElement.scrollWidth")
    p.screenshot(path=str(DOSSIER_RAPPORT / f"{navigateur.nom}_e06_mobile.png"), full_page=True)
    contexte.close()
    assert largeur <= 420, f"défilement horizontal sur mobile ({largeur}px)"


PAGES_A11Y = ["/connexion", "/catalogue", "/catalogue?q=mer", "/livres/1"]


@pytest.mark.parametrize("url", PAGES_A11Y)
def test_e07_accessibilite_axe(page, url):
    """Accessibilité de base (WCAG 2.1 A/AA via axe-core) : aucune violation grave ou critique."""
    if page.nom_navigateur != "chromium":
        pytest.skip("audit axe réalisé une fois (Chromium)")
    page.goto(url)
    resultats = Axe().run(page).response
    violations = [v for v in resultats["violations"] if v["impact"] in ("serious", "critical")]
    DOSSIER_RAPPORT.mkdir(parents=True, exist_ok=True)
    nom = url.strip("/").replace("/", "_").replace("?", "_").replace("=", "-") or "accueil"
    (DOSSIER_RAPPORT / f"axe_{nom}.json").write_text(
        json.dumps({"url": url, "violations": resultats["violations"],
                    "nb_regles_ok": len(resultats["passes"])}, indent=2, ensure_ascii=False))
    assert not violations, [(v["id"], v["impact"], v["help"]) for v in violations]
