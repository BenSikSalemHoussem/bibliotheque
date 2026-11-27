"""Compte les requêtes SQL émises par une recherche dans le catalogue (preuve du défaut Q01).

Usage : python -m scripts.compter_requetes   (crée une base temporaire de 500 livres)
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from sqlalchemy import event


def main() -> None:
    dossier = Path(tempfile.mkdtemp())
    url = f"sqlite:///{dossier / 'compte.db'}"
    subprocess.run([sys.executable, "-m", "scripts.seed", "--livres", "500"], check=True,
                   env={**os.environ, "DATABASE_URL": url}, capture_output=True)
    from app import database
    from app.services.catalogue import rechercher_livres

    database.configurer(url)
    requetes = []
    event.listen(database.engine, "before_cursor_execute", lambda *a, **k: requetes.append(a[2]))
    with database.SessionLocal() as db:
        total, resultats = rechercher_livres(db, "e", None, 1, 20)
    print(f"Recherche « e » : {len(resultats)} livres affichés sur {total} -> {len(requetes)} requêtes SQL")


if __name__ == "__main__":
    main()
