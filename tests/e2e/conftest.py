"""Serveur réel + navigateurs pour les tests de bout en bout.

Si BASE_URL est défini, les tests visent ce serveur (déjà lancé et peuplé par
scripts/seed.py). Sinon, un serveur temporaire est démarré avec une petite base.
"""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import sync_playwright

RACINE = Path(__file__).resolve().parents[2]
DOSSIER_RAPPORT = Path(os.environ.get("RAPPORT_E2E", RACINE / "reports" / "derniers" / "e2e"))
NAVIGATEURS = os.environ.get("NAVIGATEURS", "chromium,firefox,webkit").split(",")


def _port_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def attendre(url: str, delai: float = 30) -> None:
    fin = time.time() + delai
    while time.time() < fin:
        try:
            if httpx.get(f"{url}/sante", timeout=1).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.3)
    raise RuntimeError(f"Serveur {url} injoignable")


@pytest.fixture(scope="session")
def base_url(tmp_path_factory):
    if os.environ.get("BASE_URL"):
        yield os.environ["BASE_URL"].rstrip("/")
        return
    base = tmp_path_factory.mktemp("e2e") / "e2e.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{base}"}
    subprocess.run([sys.executable, "-m", "scripts.seed", "--livres", "600"], cwd=RACINE, env=env,
                   check=True, capture_output=True)
    port = _port_libre()
    serveur = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)],
        cwd=RACINE, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    url = f"http://127.0.0.1:{port}"
    try:
        attendre(url)
        yield url
    finally:
        serveur.terminate()
        serveur.wait(timeout=10)


@pytest.fixture(scope="session")
def playwright_instance():
    with sync_playwright() as p:
        yield p


@pytest.fixture(params=NAVIGATEURS)
def navigateur(request, playwright_instance):
    nom = request.param
    browser = getattr(playwright_instance, nom).launch()
    browser.nom = nom
    yield browser
    browser.close()


@pytest.fixture
def page(navigateur, base_url):
    contexte = navigateur.new_context(base_url=base_url, locale="fr-FR")
    p = contexte.new_page()
    p.nom_navigateur = navigateur.nom
    yield p
    contexte.close()


@pytest.fixture
def capture(page):
    DOSSIER_RAPPORT.mkdir(parents=True, exist_ok=True)

    def prendre(nom: str) -> None:
        page.screenshot(path=str(DOSSIER_RAPPORT / f"{page.nom_navigateur}_{nom}.png"), full_page=True)

    return prendre
