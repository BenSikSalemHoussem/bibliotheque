"""API d'authentification."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Utilisateur
from app.schemas import Connexion, InscriptionAdherent, Jeton, UtilisateurSortie
from app.securite import creer_jeton, utilisateur_courant
from app.services import utilisateurs as service

router = APIRouter(prefix="/api/auth", tags=["Authentification"])


@router.post("/connexion", response_model=Jeton)
def connexion(donnees: Connexion, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else None
    try:
        utilisateur = service.authentifier(db, donnees.email, donnees.mot_de_passe, ip)
    except service.CompteBloque as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, str(exc)) from exc
    except service.EchecConnexion as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc
    return Jeton(access_token=creer_jeton(utilisateur), role=utilisateur.role)


@router.post("/inscription", response_model=UtilisateurSortie, status_code=201)
def inscription(donnees: InscriptionAdherent, db: Session = Depends(get_db)):
    return service.inscrire(db, donnees)


@router.get("/moi", response_model=UtilisateurSortie)
def moi(utilisateur: Utilisateur = Depends(utilisateur_courant)):
    return utilisateur
