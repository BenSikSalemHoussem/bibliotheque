"""Service réservations (RM7) et pénalités (RM5)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import journaliser
from app.models import (
    Exemplaire,
    Penalite,
    Reservation,
    StatutExemplaire,
    StatutReservation,
    Utilisateur,
)
from app.services import regles
from app.services.catalogue import obtenir_livre
from app.services.erreurs import Interdit, NonTrouve
from app.services.prets import est_personnel
from app.services.regles import RegleMetierError

STATUTS_ACTIFS = (StatutReservation.EN_ATTENTE, StatutReservation.DISPONIBLE)


def reserver(db: Session, acteur: Utilisateur, livre_id: int) -> Reservation:
    """RM7 : réservation seulement si aucun exemplaire n'est disponible,
    et une seule réservation active par livre et par adhérent."""
    obtenir_livre(db, livre_id)
    disponible = db.scalar(
        select(Exemplaire.id).where(
            Exemplaire.livre_id == livre_id, Exemplaire.statut == StatutExemplaire.DISPONIBLE
        )
    )
    if disponible is not None:
        raise RegleMetierError("RM7", "Un exemplaire est disponible : empruntez-le directement.")
    existante = db.scalar(
        select(Reservation.id).where(
            Reservation.livre_id == livre_id,
            Reservation.adherent_id == acteur.id,
            Reservation.statut.in_(STATUTS_ACTIFS),
        )
    )
    if existante is not None:
        raise RegleMetierError("RM7", "Vous avez déjà une réservation active pour ce livre.")
    reservation = Reservation(livre_id=livre_id, adherent_id=acteur.id)
    db.add(reservation)
    db.flush()
    journaliser(db, "RESERVATION_CREATION", acteur.id, f"reservation:{reservation.id}")
    db.commit()
    return reservation


def lister_reservations(db: Session, acteur: Utilisateur) -> list[Reservation]:
    requete = select(Reservation).order_by(Reservation.id.desc())
    if not est_personnel(acteur):
        requete = requete.where(Reservation.adherent_id == acteur.id)
    return list(db.scalars(requete.limit(500)))


def changer_statut_reservation(
    db: Session, reservation_id: int, cible: StatutReservation, acteur: Utilisateur
) -> Reservation:
    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise NonTrouve("Réservation introuvable")
    if not est_personnel(acteur) and reservation.adherent_id != acteur.id:
        raise Interdit("Cette réservation ne vous appartient pas.")
    regles.verifier_transition_reservation(reservation.statut, cible)
    reservation.statut = cible
    journaliser(db, f"RESERVATION_{cible.value}", acteur.id, f"reservation:{reservation.id}")
    db.commit()
    return reservation


def lister_penalites(db: Session, acteur: Utilisateur) -> list[Penalite]:
    requete = select(Penalite).order_by(Penalite.id.desc())
    if not est_personnel(acteur):
        requete = requete.where(Penalite.adherent_id == acteur.id)
    return list(db.scalars(requete.limit(500)))


def payer_penalite(db: Session, penalite_id: int, acteur: Utilisateur) -> Penalite:
    penalite = db.get(Penalite, penalite_id)
    if penalite is None:
        raise NonTrouve("Pénalité introuvable")
    if penalite.payee:
        raise RegleMetierError("RM5", "Pénalité déjà payée.")
    penalite.payee = True
    journaliser(db, "PENALITE_PAIEMENT", acteur.id, f"penalite:{penalite.id}", str(penalite.montant))
    db.commit()
    return penalite
