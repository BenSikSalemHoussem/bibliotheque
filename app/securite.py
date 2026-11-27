"""Authentification, mots de passe, jetons et contrôle d'accès par rôle."""

import base64
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app import config
from app.database import get_db
from app.models import Role, Utilisateur

COOKIE_NAME = "access_token"


# --- Mots de passe ------------------------------------------------------------


# [V06 corrigé] PBKDF2-HMAC-SHA256, sel aléatoire de 16 octets, 600 000 itérations.
# Format stocké : pbkdf2_sha256$<itérations>$<sel base64>$<empreinte base64>


def _b64(octets: bytes) -> str:
    return base64.b64encode(octets).decode()


def hacher_mot_de_passe(mot_de_passe: str, sel: bytes | None = None, iterations: int | None = None) -> str:
    sel = sel or secrets.token_bytes(16)
    iterations = iterations or config.PBKDF2_ITERATIONS
    empreinte = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode(), sel, iterations)
    return f"pbkdf2_sha256${iterations}${_b64(sel)}${_b64(empreinte)}"


def verifier_mot_de_passe(mot_de_passe: str, hash_enregistre: str) -> bool:
    try:
        algo, iterations, sel, attendu = hash_enregistre.split("$")
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    calcule = hacher_mot_de_passe(mot_de_passe, base64.b64decode(sel), int(iterations))
    return hmac.compare_digest(calcule.split("$")[3], attendu)  # comparaison à temps constant


# --- Jetons JWT -----------------------------------------------------------------


def creer_jeton(utilisateur: Utilisateur) -> str:
    maintenant = datetime.now(UTC)
    charge = {
        "sub": str(utilisateur.id),
        "role": utilisateur.role.value,
        "iat": maintenant,
        "exp": maintenant + timedelta(minutes=config.TOKEN_DURATION_MINUTES),
    }
    jeton = jwt.encode(charge, config.SECRET_KEY, algorithm=config.JWT_ALGORITHM)
    return jeton.decode() if isinstance(jeton, bytes) else jeton


def lire_jeton(jeton: str) -> dict:
    try:
        return jwt.decode(
            jeton,
            config.SECRET_KEY,
            algorithms=[config.JWT_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Jeton invalide") from exc


def extraire_jeton(request: Request) -> str | None:
    entete = request.headers.get("Authorization", "")
    if entete.lower().startswith("bearer "):
        return entete[7:]
    return request.cookies.get(COOKIE_NAME)


# --- Dépendances FastAPI ------------------------------------------------------


def utilisateur_optionnel(request: Request, db: Session = Depends(get_db)) -> Utilisateur | None:
    jeton = extraire_jeton(request)
    if not jeton:
        return None
    try:
        charge = lire_jeton(jeton)
    except HTTPException:
        return None
    utilisateur = db.get(Utilisateur, int(charge["sub"]))
    if utilisateur is None or not utilisateur.actif:
        return None
    return utilisateur


def utilisateur_courant(
    utilisateur: Utilisateur | None = Depends(utilisateur_optionnel),
) -> Utilisateur:
    if utilisateur is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Authentification requise",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return utilisateur


def exiger_roles(*roles: Role):
    """Dépendance : l'utilisateur doit avoir l'un des rôles donnés."""

    def verifier(utilisateur: Utilisateur = Depends(utilisateur_courant)) -> Utilisateur:
        if utilisateur.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Accès refusé pour ce rôle")
        return utilisateur

    return verifier


personnel = exiger_roles(Role.ADMIN, Role.BIBLIOTHECAIRE)
admin_seulement = exiger_roles(Role.ADMIN)
