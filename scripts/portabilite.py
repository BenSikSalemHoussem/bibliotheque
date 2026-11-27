"""Tests de portabilité (ISO 25010 §6.8) : installation reproductible sur un autre environnement.

P1 : installation par `docker compose` (Linux + PostgreSQL 17) sur une machine sans
     dépendance Python, puis vérification de santé, contrôles DAST et tests d'API.
P2 : suite de tests complète dans un conteneur Linux neuf avec Python 3.11
     (le poste de développement est sous macOS avec Python 3.13).

Usage : python -m scripts.portabilite      (Docker requis ; rapports dans reports/portabilite/)
"""

import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import httpx

RACINE = Path(__file__).resolve().parents[1]
SORTIE = RACINE / "reports" / "portabilite"
DOCKER = shutil.which("docker") or "/Applications/Docker.app/Contents/Resources/bin/docker"
PORT = 8100
PROJET = "bibliotech-portabilite"


def executer(cmd: list[str], fichier: str, env: dict | None = None, timeout: int = 1800) -> int:
    debut = time.time()
    r = subprocess.run(
        cmd, cwd=RACINE, capture_output=True, text=True, timeout=timeout, env={**os.environ, **(env or {})}
    )
    (SORTIE / fichier).write_text(
        f"$ {' '.join(cmd)}\n# code retour {r.returncode}, durée {time.time() - debut:.0f} s\n\n"
        + r.stdout
        + "\n"
        + r.stderr,
        encoding="utf-8",
    )
    print(f"{fichier}: code {r.returncode}")
    return r.returncode


def attendre_sante(url: str, delai: int = 180) -> float:
    debut = time.time()
    while time.time() - debut < delai:
        try:
            if httpx.get(f"{url}/sante", timeout=2).status_code == 200:
                return time.time() - debut
        except httpx.HTTPError:
            pass
        time.sleep(1)
    raise RuntimeError("application injoignable")


def p1_docker_compose(resultats: dict) -> None:
    env_fichier = Path(tempfile.mkdtemp()) / ".env"
    env_fichier.write_text(
        f"SECRET_KEY={secrets.token_urlsafe(48)}\nADMIN_PASSWORD=Admin#{secrets.token_hex(4)}X\nAPP_PORT={PORT}\n"
    )
    compose = [DOCKER, "compose", "-p", PROJET, "--env-file", str(env_fichier)]
    url = f"http://127.0.0.1:{PORT}"
    try:
        code_build = executer([*compose, "up", "--build", "-d", "--wait"], "p1_docker_compose_up.txt")
        duree = attendre_sante(url)
        sgbd = (
            subprocess.run(
                [
                    *compose,
                    "exec",
                    "-T",
                    "db",
                    "psql",
                    "-U",
                    "bibliotech",
                    "-d",
                    "bibliotech",
                    "-tAc",
                    "select version(); select count(*) from livres; select count(*) from exemplaires;",
                ],
                cwd=RACINE,
                capture_output=True,
                text=True,
            )
            .stdout.strip()
            .splitlines()
        )
        (SORTIE / "p1_postgresql.txt").write_text("\n".join(sgbd), encoding="utf-8")
        executer(
            [
                sys.executable,
                "-m",
                "scripts.verifications_dast",
                "--url",
                url,
                "--sortie",
                str(SORTIE / "p1_dast_conteneur.md"),
                "--json",
                str(SORTIE / "p1_dast.json"),
            ],
            "p1_dast_conteneur.txt",
        )
        executer(
            [
                "npx",
                "-y",
                "-p",
                "newman@6",
                "newman",
                "run",
                "tests/api/bibliotech.postman_collection.json",
                "--env-var",
                f"baseUrl={url}",
                "-r",
                "cli,json",
                "--reporter-json-export",
                str(SORTIE / "p1_newman.json"),
                "--color",
                "off",
            ],
            "p1_newman_conteneur.txt",
        )
        dast = json.loads((SORTIE / "p1_dast.json").read_text())
        newman = json.loads((SORTIE / "p1_newman.json").read_text())["run"]["stats"]["assertions"]
        executer([*compose, "ps"], "p1_conteneurs.txt")
        resultats["P1"] = {
            "build_et_demarrage_code": code_build,
            "sante_ok_apres_s": round(duree, 1),
            "postgresql": sgbd[0][:60] if sgbd else None,
            "livres_en_base": int(sgbd[1]) if len(sgbd) > 1 else None,
            "dast_conformes": f"{sum(d['conforme'] for d in dast)}/{len(dast)}",
            "newman_assertions": f"{newman['total'] - newman['failed']}/{newman['total']}",
        }
    finally:
        executer([*compose, "logs", "app"], "p1_logs_application.txt")
        subprocess.run([*compose, "down", "-v"], cwd=RACINE, capture_output=True)


def p2_python_311(resultats: dict) -> None:
    script = (
        "cp -r /src /w && cd /w && python --version && "
        "pip install -q -r requirements.txt -r requirements-dev.txt && "
        "python -m pytest tests --ignore=tests/e2e -q -p no:cacheprovider --junitxml=/sortie/p2_junit.xml"
    )
    code = executer(
        [
            DOCKER,
            "run",
            "--rm",
            "-v",
            f"{RACINE}:/src:ro",
            "-v",
            f"{SORTIE}:/sortie",
            "python:3.11-slim",
            "sh",
            "-c",
            script,
        ],
        "p2_tests_linux_python311.txt",
    )
    derniere = (SORTIE / "p2_tests_linux_python311.txt").read_text().strip().splitlines()
    resultats["P2"] = {
        "code": code,
        "image": "python:3.11-slim (Debian Linux)",
        "resume_pytest": next((x for x in reversed(derniere) if "passed" in x or "failed" in x), ""),
    }


def main() -> None:
    SORTIE.mkdir(parents=True, exist_ok=True)
    resultats = {"date": datetime.now().isoformat(timespec="seconds")}
    for etape in (p1_docker_compose, p2_python_311):
        try:
            etape(resultats)
        except Exception as exc:  # noqa: BLE001 : étape notée NON EXÉCUTÉE avec sa raison
            resultats[etape.__name__] = {"statut": "NON EXÉCUTÉ", "raison": repr(exc)}
    (SORTIE / "resume.json").write_text(json.dumps(resultats, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(resultats, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
