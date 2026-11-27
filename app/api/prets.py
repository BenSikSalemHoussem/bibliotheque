"""API prêts, réservations et pénalités."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import StatutPret, StatutReservation, Utilisateur
from app.schemas import (
    PenaliteSortie,
    PretEntree,
    PretSortie,
    ReservationEntree,
    ReservationSortie,
)
from app.securite import personnel, utilisateur_courant
from app.services import prets as service
from app.services import reservations as service_res

router = APIRouter(prefix="/api", tags=["Prêts et réservations"])


# --- Prêts --------------------------------------------------------------------------------


@router.get("/prets", response_model=list[PretSortie])
def lister_prets(
    statut: StatutPret | None = None,
    adherent_id: int | None = None,
    db: Session = Depends(get_db),
    acteur: Utilisateur = Depends(utilisateur_courant),
):
    return service.lister_prets(db, acteur, statut, adherent_id)


@router.get("/prets/{pret_id}", response_model=PretSortie)
def detail_pret(
    pret_id: int, db: Session = Depends(get_db), acteur: Utilisateur = Depends(utilisateur_courant)
):
    return service.obtenir_pret(db, pret_id, acteur)


@router.post("/prets", response_model=PretSortie, status_code=201)
def creer_pret(
    donnees: PretEntree,
    db: Session = Depends(get_db),
    acteur: Utilisateur = Depends(utilisateur_courant),
):
    return service.creer_pret(db, acteur, donnees.exemplaire_id, donnees.adherent_id)


@router.post("/prets/retards")
def marquer_retards(db: Session = Depends(get_db), acteur: Utilisateur = Depends(personnel)):
    return {"prets_passes_en_retard": service.marquer_retards(db, acteur)}


@router.post("/prets/{pret_id}/valider", response_model=PretSortie)
def valider(pret_id: int, db: Session = Depends(get_db), acteur: Utilisateur = Depends(personnel)):
    return service.valider_pret(db, pret_id, acteur)


@router.post("/prets/{pret_id}/retour", response_model=PretSortie)
def retour(pret_id: int, db: Session = Depends(get_db), acteur: Utilisateur = Depends(personnel)):
    return service.retourner_pret(db, pret_id, acteur)


@router.post("/prets/{pret_id}/prolonger", response_model=PretSortie)
def prolonger(
    pret_id: int, db: Session = Depends(get_db), acteur: Utilisateur = Depends(utilisateur_courant)
):
    return service.prolonger_pret(db, pret_id, acteur)


@router.post("/prets/{pret_id}/annuler", response_model=PretSortie)
def annuler(
    pret_id: int, db: Session = Depends(get_db), acteur: Utilisateur = Depends(utilisateur_courant)
):
    return service.annuler_pret(db, pret_id, acteur)


# --- Réservations ---------------------------------------------------------------------------


@router.get("/reservations", response_model=list[ReservationSortie])
def lister_reservations(
    db: Session = Depends(get_db), acteur: Utilisateur = Depends(utilisateur_courant)
):
    return service_res.lister_reservations(db, acteur)


@router.post("/reservations", response_model=ReservationSortie, status_code=201)
def reserver(
    donnees: ReservationEntree,
    db: Session = Depends(get_db),
    acteur: Utilisateur = Depends(utilisateur_courant),
):
    return service_res.reserver(db, acteur, donnees.livre_id)


@router.post("/reservations/{reservation_id}/annuler", response_model=ReservationSortie)
def annuler_reservation(
    reservation_id: int,
    db: Session = Depends(get_db),
    acteur: Utilisateur = Depends(utilisateur_courant),
):
    return service_res.changer_statut_reservation(
        db, reservation_id, StatutReservation.ANNULEE, acteur
    )


@router.post("/reservations/{reservation_id}/expirer", response_model=ReservationSortie)
def expirer_reservation(
    reservation_id: int, db: Session = Depends(get_db), acteur: Utilisateur = Depends(personnel)
):
    return service_res.changer_statut_reservation(
        db, reservation_id, StatutReservation.EXPIREE, acteur
    )


# --- Pénalités ----------------------------------------------------------------------------------


@router.get("/penalites", response_model=list[PenaliteSortie])
def lister_penalites(
    db: Session = Depends(get_db), acteur: Utilisateur = Depends(utilisateur_courant)
):
    return service_res.lister_penalites(db, acteur)


@router.post("/penalites/{penalite_id}/payer", response_model=PenaliteSortie)
def payer(penalite_id: int, db: Session = Depends(get_db), acteur: Utilisateur = Depends(personnel)):
    return service_res.payer_penalite(db, penalite_id, acteur)
