"""Indicateurs agrégés du tableau de bord, avec filtres période / catégorie."""

from datetime import date, datetime, time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Exemplaire,
    Livre,
    Penalite,
    Pret,
    Reservation,
    Role,
    StatutExemplaire,
    StatutPret,
    StatutReservation,
    Utilisateur,
)


def indicateurs(
    db: Session,
    debut: date | None = None,
    fin: date | None = None,
    categorie_id: int | None = None,
) -> dict:
    filtres_pret = []
    if debut is not None:
        filtres_pret.append(Pret.date_demande >= datetime.combine(debut, time.min))
    if fin is not None:
        filtres_pret.append(Pret.date_demande <= datetime.combine(fin, time.max))

    base_prets = select(Pret).join(Exemplaire).join(Livre).where(*filtres_pret)
    filtre_exemplaires = []
    if categorie_id is not None:
        base_prets = base_prets.where(Livre.categorie_id == categorie_id)
        filtre_exemplaires.append(Livre.categorie_id == categorie_id)
    sous_prets = base_prets.subquery()

    par_statut = {s.value: 0 for s in StatutPret}
    for statut, nombre in db.execute(
        select(sous_prets.c.statut, func.count()).group_by(sous_prets.c.statut)
    ):
        par_statut[statut.value if hasattr(statut, "value") else statut] = nombre

    total_ex = db.scalar(
        select(func.count()).select_from(Exemplaire).join(Livre).where(*filtre_exemplaires)
    )
    pretes = db.scalar(
        select(func.count())
        .select_from(Exemplaire)
        .join(Livre)
        .where(Exemplaire.statut == StatutExemplaire.PRETE, *filtre_exemplaires)
    )

    top = db.execute(
        select(Livre.id, Livre.titre, func.count(sous_prets.c.id).label("nb"))
        .join(Exemplaire, Exemplaire.livre_id == Livre.id)
        .join(sous_prets, sous_prets.c.exemplaire_id == Exemplaire.id)
        .group_by(Livre.id, Livre.titre)
        .order_by(func.count(sous_prets.c.id).desc(), Livre.titre)
        .limit(5)
    ).all()

    impayees = db.scalar(
        select(func.coalesce(func.sum(Penalite.montant), 0)).where(Penalite.payee.is_(False))
    )
    return {
        "prets_par_statut": par_statut,
        "prets_total": sum(par_statut.values()),
        "prets_en_retard": par_statut[StatutPret.EN_RETARD.value],
        "exemplaires_total": total_ex,
        "exemplaires_pretes": pretes,
        "taux_occupation": round(100 * pretes / total_ex, 1) if total_ex else 0.0,
        "top_livres": [{"id": t.id, "titre": t.titre, "nb_prets": t.nb} for t in top],
        "penalites_impayees": round(float(impayees), 3),
        "reservations_actives": db.scalar(
            select(func.count())
            .select_from(Reservation)
            .where(
                Reservation.statut.in_(
                    (StatutReservation.EN_ATTENTE, StatutReservation.DISPONIBLE)
                )
            )
        ),
        "adherents_actifs": db.scalar(
            select(func.count())
            .select_from(Utilisateur)
            .where(Utilisateur.role == Role.ADHERENT, Utilisateur.actif.is_(True))
        ),
    }
