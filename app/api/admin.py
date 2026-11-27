"""API administration : utilisateurs, journal d'audit, tableau de bord."""

from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import JournalAudit, Role, Utilisateur
from app.schemas import AuditSortie, UtilisateurCreation, UtilisateurMaj, UtilisateurSortie
from app.securite import admin_seulement, personnel
from app.services import tableau_de_bord
from app.services import utilisateurs as service

router = APIRouter(prefix="/api", tags=["Administration"])


@router.get("/utilisateurs", response_model=list[UtilisateurSortie])
def lister(
    role: Role | None = None, db: Session = Depends(get_db), _: Utilisateur = Depends(personnel)
):
    return service.lister_utilisateurs(db, role)


@router.post("/utilisateurs", response_model=UtilisateurSortie, status_code=201)
def creer(
    donnees: UtilisateurCreation,
    db: Session = Depends(get_db),
    acteur: Utilisateur = Depends(admin_seulement),
):
    return service.creer_utilisateur(db, donnees, acteur)


@router.get("/utilisateurs/{utilisateur_id}", response_model=UtilisateurSortie)
def detail(utilisateur_id: int, db: Session = Depends(get_db), _: Utilisateur = Depends(personnel)):
    return service.obtenir_utilisateur(db, utilisateur_id)


@router.patch("/utilisateurs/{utilisateur_id}", response_model=UtilisateurSortie)
def modifier(
    utilisateur_id: int,
    donnees: UtilisateurMaj,
    db: Session = Depends(get_db),
    acteur: Utilisateur = Depends(admin_seulement),
):
    return service.modifier_utilisateur(db, utilisateur_id, donnees, acteur)


@router.delete("/utilisateurs/{utilisateur_id}", status_code=204)
def desactiver(
    utilisateur_id: int, db: Session = Depends(get_db), acteur: Utilisateur = Depends(admin_seulement)
):
    service.desactiver_utilisateur(db, utilisateur_id, acteur)
    return Response(status_code=204)


@router.get("/audit", response_model=list[AuditSortie])
def journal(
    action: str | None = Query(default=None, max_length=60),
    utilisateur_id: int | None = None,
    limite: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
    _: Utilisateur = Depends(admin_seulement),
):
    requete = select(JournalAudit).order_by(JournalAudit.id.desc()).limit(limite)
    if action:
        requete = requete.where(JournalAudit.action == action)
    if utilisateur_id is not None:
        requete = requete.where(JournalAudit.utilisateur_id == utilisateur_id)
    return db.scalars(requete).all()


@router.get("/tableau-de-bord")
def indicateurs(
    debut: date | None = None,
    fin: date | None = None,
    categorie_id: int | None = None,
    db: Session = Depends(get_db),
    _: Utilisateur = Depends(personnel),
):
    return tableau_de_bord.indicateurs(db, debut, fin, categorie_id)
