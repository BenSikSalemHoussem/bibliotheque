"""Campagne de tests complète : exécute toutes les couches et range les preuves.

Usage :
  python -m scripts.campagne --phase avant     # version vulnérable
  python -m scripts.campagne --phase apres     # version corrigée
  python -m scripts.campagne --phase apres --etapes tests,sast    # seulement certaines étapes

Chaque outil écrit ses rapports dans reports/<phase>/. Un outil qui ne peut pas
s'exécuter est noté « NON EXÉCUTÉ » avec la raison (règle d'or du cahier des charges).
"""

import argparse
import csv
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import httpx

RACINE = Path(__file__).resolve().parents[1]
PY = sys.executable
BIN = Path(PY).parent
ETAPES = ["tests", "securite", "fiabilite", "sast", "sca", "qualite", "dast", "zap", "api", "e2e", "perf"]
DOCKER = shutil.which("docker") or "/Applications/Docker.app/Contents/Resources/bin/docker"


def outil(nom: str) -> str:
    chemin = BIN / nom
    return str(chemin) if chemin.exists() else nom


def lancer(cmd: list[str], sortie: Path | None = None, env: dict | None = None, timeout: int = 1800) -> int:
    print("  $", " ".join(str(c) for c in cmd), flush=True)
    resultat = subprocess.run(
        cmd, cwd=RACINE, env={**os.environ, **(env or {})}, capture_output=True, text=True, timeout=timeout
    )
    if sortie:
        sortie.parent.mkdir(parents=True, exist_ok=True)
        sortie.write_text(
            resultat.stdout + ("\n" + resultat.stderr if resultat.stderr else ""), encoding="utf-8"
        )
    return resultat.returncode


def junit(fichier: Path) -> dict:
    if not fichier.exists():
        return {}
    racine = ET.parse(fichier).getroot()  # noqa: S314 (rapport JUnit produit par nos propres tests)
    suites = racine.iter("testsuite")
    total = {"tests": 0, "echecs": 0, "erreurs": 0, "ignores": 0}
    for s in suites:
        total["tests"] += int(s.get("tests", 0))
        total["echecs"] += int(s.get("failures", 0))
        total["erreurs"] += int(s.get("errors", 0))
        total["ignores"] += int(s.get("skipped", 0))
    total["reussis"] = total["tests"] - total["echecs"] - total["erreurs"] - total["ignores"]
    return total


def pytest_couche(
    chemins: list[str], dossier: Path, nom: str, extra: list[str] | None = None, env: dict | None = None
) -> dict:
    dossier.mkdir(parents=True, exist_ok=True)
    cmd = [
        PY,
        "-m",
        "pytest",
        *chemins,
        f"--junitxml={dossier / f'{nom}.xml'}",
        f"--html={dossier / f'{nom}.html'}",
        "--self-contained-html",
        "-q",
        *(extra or []),
    ]
    code = lancer(cmd, dossier / f"{nom}.txt", env=env)
    return {"code": code, **junit(dossier / f"{nom}.xml")}


# --- Serveur applicatif ----------------------------------------------------------------------


class Serveur:
    def __init__(self, port: int, nb_livres: int):
        self.port, self.nb_livres = port, nb_livres
        self.url = f"http://127.0.0.1:{port}"
        self.dossier = Path(tempfile.mkdtemp(prefix="bibliotech_"))
        self.env = {"DATABASE_URL": f"sqlite:///{self.dossier / 'campagne.db'}", "PORT": str(port)}
        self.process = None

    def __enter__(self):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", self.port)) == 0:
                raise RuntimeError(f"Le port {self.port} est déjà utilisé")
        lancer([PY, "-m", "scripts.seed", "--livres", str(self.nb_livres)], env=self.env)
        self.process = subprocess.Popen(
            [PY, "-m", "app"],
            cwd=RACINE,
            env={**os.environ, **self.env},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        fin = time.time() + 30
        while time.time() < fin:
            try:
                if httpx.get(f"{self.url}/sante", timeout=1).status_code == 200:
                    print(f"  serveur prêt sur {self.url} ({self.nb_livres} livres)")
                    return self
            except httpx.HTTPError:
                time.sleep(0.3)
        raise RuntimeError("Le serveur n'a pas démarré")

    def __exit__(self, *exc):
        if self.process:
            self.process.terminate()
            self.process.wait(timeout=10)
        shutil.rmtree(self.dossier, ignore_errors=True)


# --- Étapes ----------------------------------------------------------------------------------


def etape_tests(d: Path, _):
    dossier = d / "tests"
    res = pytest_couche(
        ["tests/unit", "tests/integration"],
        dossier,
        "unitaires_integration",
        [
            "--cov=app",
            f"--cov-report=html:{dossier / 'couverture'}",
            f"--cov-report=xml:{dossier / 'couverture.xml'}",
            f"--cov-report=json:{dossier / 'couverture.json'}",
            "--cov-report=term",
        ],
    )
    (dossier / "couverture" / ".gitignore").unlink(missing_ok=True)  # pour versionner le rapport HTML
    cov = json.loads((dossier / "couverture.json").read_text())["totals"]
    res["couverture_lignes"] = round(cov["percent_covered"], 1)
    res["couverture_branches"] = round(100 * cov["covered_branches"] / max(cov["num_branches"], 1), 1)
    return res


def etape_securite(d: Path, _):
    return pytest_couche(["tests/security"], d / "securite", "tests_securite")


def etape_fiabilite(d: Path, _):
    return pytest_couche(["tests/reliability"], d / "fiabilite", "tests_fiabilite")


def etape_sast(d: Path, _):
    dossier = d / "sast"
    dossier.mkdir(parents=True, exist_ok=True)
    for fmt, ext in (("json", "json"), ("html", "html"), ("txt", "txt")):
        lancer([outil("bandit"), "-r", "app", "-f", fmt, "-o", str(dossier / f"bandit.{ext}")])
    donnees = json.loads((dossier / "bandit.json").read_text())
    par_gravite = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for r in donnees["results"]:
        par_gravite[r["issue_severity"]] += 1
    return {
        "alertes": len(donnees["results"]),
        **par_gravite,
        "regles": sorted({r["test_id"] for r in donnees["results"]}),
        "lignes_analysees": donnees["metrics"]["_totals"]["loc"],
    }


def etape_sca(d: Path, _):
    dossier = d / "sca"
    dossier.mkdir(parents=True, exist_ok=True)
    lancer(
        [outil("pip-audit"), "-r", "requirements.txt", "-f", "json", "-o", str(dossier / "pip-audit.json")]
    )
    lancer([outil("pip-audit"), "-r", "requirements.txt", "--desc", "on"], dossier / "pip-audit.txt")
    donnees = json.loads((dossier / "pip-audit.json").read_text())
    vulns = [
        (dep["name"], dep["version"], v["id"])
        for dep in donnees["dependencies"]
        for v in dep.get("vulns", [])
    ]
    return {
        "dependances": len(donnees["dependencies"]),
        "vulnerabilites": len(vulns),
        "paquets_vulnerables": sorted({f"{n}=={v}" for n, v, _ in vulns}),
    }


def etape_qualite(d: Path, _):
    dossier = d / "qualite"
    code_ruff = lancer(
        [outil("ruff"), "check", "app", "scripts", "--output-format", "concise", "--no-cache"],
        dossier / "ruff.txt",
    )
    lancer(
        [outil("ruff"), "check", "app", "scripts", "--output-format", "json", "--no-cache"],
        dossier / "ruff.json",
    )
    lancer([outil("radon"), "cc", "app", "-s", "-a"], dossier / "radon_complexite.txt")
    lancer([outil("radon"), "mi", "app", "-s"], dossier / "radon_maintenabilite.txt")
    lancer([outil("radon"), "cc", "app", "-j"], dossier / "radon_cc.json")
    ruff_json = (dossier / "ruff.json").read_text()
    try:
        nb_ruff = len(json.loads(ruff_json[: ruff_json.rindex("]") + 1]))
    except ValueError:
        nb_ruff = None
    blocs = [
        b
        for f in json.loads((dossier / "radon_cc.json").read_text()).values()
        if isinstance(f, list)
        for b in f
    ]
    complexites = [b["complexity"] for b in blocs]
    return {
        "code_ruff": code_ruff,
        "alertes_ruff": nb_ruff,
        "complexite_moyenne": round(sum(complexites) / len(complexites), 2),
        "complexite_max": max(complexites),
        "fonctions_complexite_sup_10": sorted(
            f"{b['name']} ({b['complexity']})" for b in blocs if b["complexity"] > 10
        ),
    }


def etape_dast(d: Path, srv: "Serveur"):
    dossier = d / "dast"
    dossier.mkdir(parents=True, exist_ok=True)
    lancer(
        [
            PY,
            "-m",
            "scripts.verifications_dast",
            "--url",
            srv.url,
            "--sortie",
            str(dossier / "verifications_dast.md"),
            "--json",
            str(dossier / "verifications.json"),
        ],
        dossier / "verifications.txt",
    )
    res = json.loads((dossier / "verifications.json").read_text())
    return {
        "conformes": sum(r["conforme"] for r in res),
        "total": len(res),
        "non_conformes": [r["id"] for r in res if not r["conforme"]],
    }


def etape_zap(d: Path, _):
    dossier = d / "dast"
    dossier.mkdir(parents=True, exist_ok=True)
    if subprocess.run([DOCKER, "info"], capture_output=True).returncode != 0:
        return {"statut": "NON EXÉCUTÉ", "raison": "Docker indisponible (voir docs/07_guide_installation.md)"}
    # Petite base dédiée : le spider de ZAP parcourt toutes les pages.
    with Serveur(8010, 40) as srv_zap:
        cible = srv_zap.url.replace("127.0.0.1", "host.docker.internal")
        os.chmod(dossier, 0o777)  # noqa: S103 (le conteneur ZAP, uid 1000, doit écrire son rapport)
        code = lancer(
            [
                DOCKER,
                "run",
                "--rm",
                "-v",
                f"{dossier}:/zap/wrk:rw",
                "ghcr.io/zaproxy/zaproxy:stable",
                "zap-full-scan.py",
                "-t",
                cible,
                "-m",
                "2",
                "-T",
                "20",
                "-r",
                "zap.html",
                "-J",
                "zap.json",
                "-w",
                "zap.md",
                "-I",
            ],
            dossier / "zap_console.txt",
            timeout=3600,
        )
    if not (dossier / "zap.json").exists():
        return {"statut": "ÉCHEC", "code": code}
    alertes = [a for site in json.loads((dossier / "zap.json").read_text())["site"] for a in site["alerts"]]
    noms = {"3": "High", "2": "Medium", "1": "Low", "0": "Informational"}
    par_risque = {v: 0 for v in noms.values()}
    for a in alertes:
        par_risque[noms[a["riskcode"]]] += 1
    return {
        "statut": "EXÉCUTÉ",
        "alertes": len(alertes),
        **par_risque,
        "liste": sorted(f"[{noms[a['riskcode']]}] {a['alert']}" for a in alertes),
    }


def etape_api(d: Path, srv: "Serveur"):
    dossier = d / "api"
    dossier.mkdir(parents=True, exist_ok=True)
    npx = shutil.which("npx")
    if not npx:
        return {"statut": "NON EXÉCUTÉ", "raison": "Node.js/npx absent"}
    lancer(
        [
            npx,
            "-y",
            "-p",
            "newman@6",
            "-p",
            "newman-reporter-htmlextra",
            "newman",
            "run",
            "tests/api/bibliotech.postman_collection.json",
            "--env-var",
            f"baseUrl={srv.url}",
            "-r",
            "cli,junit,htmlextra,json",
            "--reporter-junit-export",
            str(dossier / "newman.xml"),
            "--reporter-htmlextra-export",
            str(dossier / "newman.html"),
            "--reporter-json-export",
            str(dossier / "newman.json"),
            "--color",
            "off",
        ],
        dossier / "newman.txt",
        timeout=600,
    )
    stats = json.loads((dossier / "newman.json").read_text())["run"]["stats"]
    return {
        "requetes": stats["requests"]["total"],
        "assertions": stats["assertions"]["total"],
        "assertions_echouees": stats["assertions"]["failed"],
    }


def etape_e2e(d: Path, srv: "Serveur"):
    return pytest_couche(
        ["tests/e2e"], d / "e2e", "tests_e2e", env={"BASE_URL": srv.url, "RAPPORT_E2E": str(d / "e2e")}
    )


def etape_perf(d: Path, srv: "Serveur"):
    dossier = d / "perf"
    dossier.mkdir(parents=True, exist_ok=True)
    # LOCUST permet d'utiliser le générateur de charge d'un autre environnement :
    # Locust exige urllib3 >= 2, incompatible avec la dépendance vulnérable figée en v1.0.
    lancer(
        [
            os.environ.get("LOCUST", outil("locust")),
            "-f",
            "tests/perf/locustfile.py",
            "--headless",
            "-u",
            "20",
            "-r",
            "5",
            "-t",
            "60s",
            "--host",
            srv.url,
            "--csv",
            str(dossier / "locust"),
            "--html",
            str(dossier / "locust.html"),
            "--only-summary",
        ],
        dossier / "locust.txt",
        timeout=300,
    )
    lignes = list(csv.DictReader(open(dossier / "locust_stats.csv", encoding="utf-8")))
    par_route = {}
    for ligne in lignes:
        if ligne["Name"] == "Aggregated":
            continue
        par_route[ligne["Name"]] = {
            "requetes": int(ligne["Request Count"]),
            "echecs": int(ligne["Failure Count"]),
            "mediane_ms": float(ligne["50%"]),
            "p95_ms": float(ligne["95%"]),
            "moyenne_ms": round(float(ligne["Average Response Time"]), 1),
        }
    conso = [v for k, v in par_route.items() if "connexion" not in k]
    total = sum(v["requetes"] for v in conso)
    p95_max = max(v["p95_ms"] for v in conso)
    agg = next(x for x in lignes if x["Name"] == "Aggregated")
    return {
        "utilisateurs": 20,
        "duree_s": 60,
        "requetes": int(agg["Request Count"]),
        "debit_req_s": round(float(agg["Requests/s"]), 1),
        "echecs": int(agg["Failure Count"]),
        "p95_global_ms": float(agg["95%"]),
        "p95_max_consultation_ms": p95_max,
        "requetes_consultation": total,
        "exigence_p95_500ms": p95_max < 500,
        "par_route": par_route,
    }


FONCTIONS = {n: globals()[f"etape_{n}"] for n in ETAPES}
AVEC_SERVEUR = {"dast", "api", "e2e", "perf"}


def ecrire_resume(d: Path, phase: str, resultats: dict) -> None:
    contexte = {
        "phase": phase,
        "date": datetime.now().isoformat(timespec="seconds"),
        "commit": subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=RACINE, capture_output=True, text=True
        ).stdout.strip(),
        "tag": subprocess.run(
            ["git", "describe", "--tags", "--always"], cwd=RACINE, capture_output=True, text=True
        ).stdout.strip(),
        "python": platform.python_version(),
        "systeme": f"{platform.system()} {platform.release()}",
    }
    ancien = json.loads((d / "resume.json").read_text()) if (d / "resume.json").exists() else {}
    ancien.setdefault("resultats", {}).update(resultats)
    ancien["contexte"] = contexte
    (d / "resume.json").write_text(json.dumps(ancien, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(resultats, indent=2, ensure_ascii=False))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--phase", required=True, help="avant | apres | derniers")
    p.add_argument("--etapes", default=",".join(ETAPES))
    p.add_argument("--port", type=int, default=8000)
    a = p.parse_args()
    d = RACINE / "reports" / a.phase
    d.mkdir(parents=True, exist_ok=True)
    demandees = [e for e in a.etapes.split(",") if e]
    resultats = {}

    def executer(nom, srv=None):
        print(f"\n=== {nom} ===", flush=True)
        debut = time.time()
        try:
            resultats[nom] = FONCTIONS[nom](d, srv)
        except Exception as exc:  # noqa: BLE001 : on note l'échec de l'outil, on continue
            resultats[nom] = {"statut": "NON EXÉCUTÉ", "raison": f"{type(exc).__name__}: {exc}"}
        resultats[nom]["duree_s"] = round(time.time() - debut, 1)

    for nom in [e for e in demandees if e not in AVEC_SERVEUR]:
        executer(nom)
    avec = [e for e in demandees if e in AVEC_SERVEUR]
    if avec:
        print("\n=== démarrage du serveur (10 000 livres) ===")
        with Serveur(a.port, 10_000) as srv:
            for nom in avec:
                executer(nom, srv)
    ecrire_resume(d, a.phase, resultats)


if __name__ == "__main__":
    main()
