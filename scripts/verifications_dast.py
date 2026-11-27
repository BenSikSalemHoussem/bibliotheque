"""Vérifications DAST « manuelles » scriptées (boîte noire), sur le modèle des tests D01-D07 du TP3.

L'application doit tourner. Chaque vérification envoie une vraie requête HTTP et
compare le comportement observé au comportement sûr attendu.

Usage : python -m scripts.verifications_dast --url http://127.0.0.1:8000 --sortie rapport.md
"""

import argparse
import json
from datetime import datetime, timedelta

import httpx
import jwt

ENTETES = ("content-security-policy", "x-frame-options", "x-content-type-options")


def d01(c):
    r = c.get("/catalogue")
    manquants = [e for e in ENTETES if e not in r.headers]
    return not manquants, "manquants : " + ", ".join(manquants) if manquants else "les 3 en-têtes présents"


def d02(c):
    serveur = c.get("/catalogue").headers.get("server")
    return serveur is None, f"Server: {serveur}" if serveur else "en-tête Server absent"


def d03(c):
    r = c.get("/catalogue", params={"q": "<script>alert(1)</script>"})
    brut = "<script>alert(1)</script>" in r.text
    return not brut, "script renvoyé tel quel (exécutable)" if brut else "texte échappé (&lt;script&gt;)"


def d04(c):
    r = c.get(
        "/api/livres", params={"q": "zzz') UNION SELECT id, email, mot_de_passe_hash, 0 FROM utilisateurs --"}
    )
    fuite = "@bibliotech.tn" in r.text
    if fuite:
        exemple = next(x for x in r.json()["resultats"] if "@" in x["isbn"])
        return False, f"comptes exposés, ex. {exemple['isbn']} / hash {exemple['titre']}"
    return True, f"HTTP {r.status_code}, aucune donnée de compte"


def d05(c):
    r = c.get("/api/livres", params={"q": "x') OR 1=1 --"})
    total = r.json().get("total") if r.status_code == 200 else None
    return total == 0, f"HTTP {r.status_code}, total = {total}"


def d06(c):
    r = c.get("/api/livres", params={"q": "'"})
    trace = "Traceback" in r.text or "sqlite3" in r.text
    return not trace, f"HTTP {r.status_code}, " + ("trace Python/SQL affichée" if trace else "aucune trace")


def jeton_csrf(c) -> str:
    """Récupère le jeton anti-CSRF posé par la page de connexion (absent en v1.0)."""
    c.get("/connexion")
    return c.cookies.get("csrf_token", "")


def d07(c, email, mdp):
    data = {"email": email, "mot_de_passe": mdp, "csrf_token": jeton_csrf(c)}
    r = c.post("/connexion", data=data, follow_redirects=False)
    cookie = r.headers.get("set-cookie", "")
    ok = "httponly" in cookie.lower() and "samesite" in cookie.lower()
    options = [o.strip() for o in cookie.split(";")[1:]] or ["aucune"]
    return ok, "options du cookie : " + ", ".join(options)


def d08(c, email, mdp):
    for _ in range(5):
        c.post("/api/auth/connexion", json={"email": email, "mot_de_passe": "mauvais"})
    r = c.post("/api/auth/connexion", json={"email": email, "mot_de_passe": mdp})
    return r.status_code in (
        401,
        429,
    ) and r.status_code != 200, f"6e tentative (bon mot de passe) : HTTP {r.status_code}"


def d09(c):
    faux = jwt.encode(
        {"sub": "1", "role": "ADMIN", "exp": datetime.utcnow() + timedelta(hours=1)},
        "secret123",
        algorithm="HS256",
    )
    faux = faux.decode() if isinstance(faux, bytes) else faux
    r = c.get("/api/audit", headers={"Authorization": f"Bearer {faux}"})
    return r.status_code == 401, f"jeton forgé (secret « secret123 ») : HTTP {r.status_code}"


def d10(c):
    email = f"intrus{datetime.now():%H%M%S%f}@exemple.tn"
    r = c.post(
        "/api/auth/inscription",
        json={"email": email, "nom": "Intrus", "mot_de_passe": "Intrus#2026x", "role": "ADMIN"},
    )
    role = r.json().get("role") if r.status_code == 201 else None
    return role != "ADMIN", f"HTTP {r.status_code}, rôle obtenu : {role}"


def d11(c):
    r = c.post(
        "/connexion",
        data={"email": "adherent5@bibliotech.tn", "mot_de_passe": "Adherent#2026"},
        follow_redirects=False,
    )
    accepte = r.status_code == 303
    return not accepte, f"formulaire POST sans jeton anti-CSRF : HTTP {r.status_code}" + (
        " (connexion acceptée)" if accepte else ""
    )


def d12(c):
    r = c.get("/catalogue", params={"page": "6" * 40})
    return r.status_code < 500, f"page=666…6 (40 chiffres) : HTTP {r.status_code}"


VERIFICATIONS = [
    (
        "D01",
        "En-têtes de sécurité CSP, X-Frame-Options, X-Content-Type-Options",
        "Les 3 en-têtes présents",
        d01,
    ),
    ("D02", "Ligne Server de la réponse", "Pas de nom/version du serveur", d02),
    ("D03", "/catalogue?q=<script>alert(1)</script>", "Texte affiché tel quel, non exécuté", d03),
    ("D04", "Recherche : ') UNION SELECT ... FROM utilisateurs --", "Aucune donnée de compte", d04),
    ("D05", "Recherche : x') OR 1=1 --", "0 résultat (pas tout le catalogue)", d05),
    ("D06", "Recherche avec une apostrophe ' seule", "Aucune trace technique", d06),
    ("D07", "Cookie de session après connexion web", "HttpOnly et SameSite", d07),
    ("D08", "5 mots de passe faux puis le bon", "Compte bloqué temporairement", d08),
    ("D09", "Jeton JWT forgé avec un secret faible", "HTTP 401", d09),
    ("D10", 'Inscription publique avec "role": "ADMIN"', "Rôle ADHERENT imposé", d10),
    ("D11", "Formulaire de connexion soumis sans jeton anti-CSRF (alerte ZAP)", "Requête refusée", d11),
    ("D12", "Numéro de page démesuré (alerte ZAP Integer Overflow)", "Erreur 4xx, jamais 500", d12),
]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8000")
    p.add_argument("--sortie", default=None)
    p.add_argument("--json", default=None)
    a = p.parse_args()

    lignes = ["| ID | Test | Résultat attendu (sûr) | Observé | Verdict |", "|---|---|---|---|---|"]
    resultats = []
    for ident, test, attendu, fonction in VERIFICATIONS:
        # Un client neuf par vérification : une erreur 500 de la vérification précédente
        # peut fermer la connexion réutilisée (keep-alive).
        with httpx.Client(base_url=a.url, timeout=30) as c:
            if fonction is d07:
                ok, obs = fonction(c, "adherent3@bibliotech.tn", "Adherent#2026")
            elif fonction is d08:
                ok, obs = fonction(c, "adherent4@bibliotech.tn", "Adherent#2026")
            else:
                ok, obs = fonction(c)
        verdict = "Conforme" if ok else "NON conforme"
        resultats.append({"id": ident, "test": test, "attendu": attendu, "observe": obs, "conforme": ok})
        lignes.append(f"| {ident} | {test} | {attendu} | {obs.replace('|', '/')} | {verdict} |")
        print(f"{ident} {verdict:13} {obs}")
    nb = sum(r["conforme"] for r in resultats)
    lignes.append(
        f"\n**{nb}/{len(resultats)} vérifications conformes** "
        f"({datetime.now():%Y-%m-%d %H:%M}, cible {a.url})."
    )
    if a.sortie:
        with open(a.sortie, "w", encoding="utf-8") as f:
            f.write("\n".join(lignes) + "\n")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(resultats, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
