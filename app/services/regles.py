"""Règles métier pures (sans base de données) : faciles à tester unitairement.

Chaque fonction porte l'identifiant de la règle qu'elle implémente (RMx),
voir docs/02_regles_metier.md.
"""

from datetime import date, timedelta

from app import config
from app.models import StatutPret, StatutReservation


class RegleMetierError(Exception):
    """Violation d'une règle métier. `code` = identifiant de la règle."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# --- RM6 : ISBN-13 valide -------------------------------------------------


def isbn13_valide(isbn: str) -> bool:
    """Vérifie un ISBN-13 : 13 chiffres, préfixe 978/979, clé de contrôle correcte."""
    if not isinstance(isbn, str) or len(isbn) != 13 or not isbn.isdigit():
        return False
    if not isbn.startswith(("978", "979")):
        return False
    total = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(isbn[:12]))
    cle = (10 - total % 10) % 10
    return cle == int(isbn[12])


def calculer_cle_isbn13(debut12: str) -> str:
    """Retourne l'ISBN-13 complet à partir de ses 12 premiers chiffres."""
    total = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(debut12))
    return debut12 + str((10 - total % 10) % 10)


# --- RM1 / RM2 : droit d'emprunter -----------------------------------------


def verifier_droit_emprunt(nb_prets_actifs: int, a_retard: bool, penalites_impayees: float) -> None:
    if a_retard:
        raise RegleMetierError("RM2", "Emprunt refusé : un prêt est en retard.")
    if penalites_impayees > 0:
        raise RegleMetierError("RM2", "Emprunt refusé : pénalité impayée.")
    if nb_prets_actifs >= config.MAX_PRETS_ACTIFS:
        raise RegleMetierError(
            "RM1", f"Quota atteint : {config.MAX_PRETS_ACTIFS} prêts simultanés maximum."
        )


# --- RM4 : durée et prolongation --------------------------------------------


def date_echeance(debut: date) -> date:
    return debut + timedelta(days=config.DUREE_PRET_JOURS)


def verifier_prolongation(statut: StatutPret, prolongations: int, reserve_par_autre: bool) -> None:
    if statut != StatutPret.EN_COURS:
        raise RegleMetierError("RM4", "Seul un prêt en cours peut être prolongé.")
    if prolongations >= config.MAX_PROLONGATIONS:
        raise RegleMetierError("RM4", "Nombre maximal de prolongations atteint.")
    if reserve_par_autre:
        raise RegleMetierError("RM4", "Prolongation refusée : livre réservé par un autre adhérent.")


# --- RM5 : pénalité de retard -------------------------------------------------


def calculer_penalite(echeance: date, retour: date) -> float:
    """0,5 DT par jour de retard, plafonné à 10 DT. 0 si rendu à temps."""
    jours = (retour - echeance).days
    if jours <= 0:
        return 0.0
    return min(round(jours * config.PENALITE_PAR_JOUR, 3), config.PENALITE_PLAFOND)


# --- RM8 : automates de statuts ----------------------------------------------

TRANSITIONS_PRET: dict[StatutPret, set[StatutPret]] = {
    StatutPret.DEMANDE: {StatutPret.EN_COURS, StatutPret.ANNULE},
    StatutPret.EN_COURS: {StatutPret.EN_RETARD, StatutPret.RENDU},
    StatutPret.EN_RETARD: {StatutPret.RENDU},
    StatutPret.RENDU: set(),
    StatutPret.ANNULE: set(),
}

TRANSITIONS_RESERVATION: dict[StatutReservation, set[StatutReservation]] = {
    StatutReservation.EN_ATTENTE: {
        StatutReservation.DISPONIBLE,
        StatutReservation.ANNULEE,
    },
    StatutReservation.DISPONIBLE: {
        StatutReservation.HONOREE,
        StatutReservation.ANNULEE,
        StatutReservation.EXPIREE,
    },
    StatutReservation.HONOREE: set(),
    StatutReservation.ANNULEE: set(),
    StatutReservation.EXPIREE: set(),
}


def verifier_transition_pret(actuel: StatutPret, cible: StatutPret) -> None:
    if cible not in TRANSITIONS_PRET[actuel]:
        raise RegleMetierError("RM8", f"Transition interdite : {actuel.value} -> {cible.value}.")


def verifier_transition_reservation(actuel: StatutReservation, cible: StatutReservation) -> None:
    if cible not in TRANSITIONS_RESERVATION[actuel]:
        raise RegleMetierError("RM8", f"Transition interdite : {actuel.value} -> {cible.value}.")


def est_en_retard(echeance: date | None, aujourd_hui: date) -> bool:
    return echeance is not None and aujourd_hui > echeance
