"""Tests unitaires des règles métier (boîte noire : partitions et valeurs limites)."""

from datetime import date, timedelta

import pytest

from app.models import StatutPret, StatutReservation
from app.services import regles
from app.services.regles import RegleMetierError

pytestmark = pytest.mark.unit


# --- RM6 : ISBN-13 -------------------------------------------------------------------------


@pytest.mark.parametrize("isbn", ["9782070360024", "9780201896831", "9791032305690"])
def test_rm6_isbn_valides(isbn):
    assert regles.isbn13_valide(isbn)


@pytest.mark.parametrize(
    "isbn, raison",
    [
        ("9782070360025", "clé de contrôle fausse"),
        ("978207036002", "12 chiffres"),
        ("97820703600245", "14 chiffres"),
        ("97820703600A4", "lettre"),
        ("9772070360025", "préfixe 977 (clé correcte)"),
        ("", "vide"),
        (None, "pas une chaîne"),
    ],
)
def test_rm6_isbn_invalides(isbn, raison):
    assert not regles.isbn13_valide(isbn), raison


def test_rm6_calcul_cle():
    assert regles.calculer_cle_isbn13("978207036002") == "9782070360024"


# --- RM5 : pénalités (valeurs limites autour de 0 et du plafond de 20 jours) --------------


ECHEANCE = date(2026, 1, 10)


@pytest.mark.parametrize(
    "jours_retard, attendu",
    [(-5, 0.0), (-1, 0.0), (0, 0.0), (1, 0.5), (2, 1.0), (19, 9.5), (20, 10.0), (21, 10.0), (365, 10.0)],
)
def test_rm5_penalite(jours_retard, attendu):
    retour = ECHEANCE + timedelta(days=jours_retard)
    assert regles.calculer_penalite(ECHEANCE, retour) == attendu


# --- RM1 / RM2 : droit d'emprunter -------------------------------------------------------------


@pytest.mark.parametrize("nb_actifs", [0, 1, 2])
def test_rm1_sous_le_quota(nb_actifs):
    regles.verifier_droit_emprunt(nb_actifs, False, 0.0)


@pytest.mark.parametrize("nb_actifs", [3, 4])
def test_rm1_quota_atteint(nb_actifs):
    with pytest.raises(RegleMetierError) as exc:
        regles.verifier_droit_emprunt(nb_actifs, False, 0.0)
    assert exc.value.code == "RM1"


def test_rm2_retard_bloque():
    with pytest.raises(RegleMetierError) as exc:
        regles.verifier_droit_emprunt(0, True, 0.0)
    assert exc.value.code == "RM2"


@pytest.mark.parametrize("montant", [0.5, 10.0])
def test_rm2_penalite_impayee_bloque(montant):
    with pytest.raises(RegleMetierError) as exc:
        regles.verifier_droit_emprunt(0, False, montant)
    assert exc.value.code == "RM2"


# --- RM4 : durée et prolongation ------------------------------------------------------------------


def test_rm4_echeance_14_jours():
    assert regles.date_echeance(date(2026, 2, 20)) == date(2026, 3, 6)


def test_rm4_prolongation_autorisee():
    regles.verifier_prolongation(StatutPret.EN_COURS, 0, False)


@pytest.mark.parametrize(
    "statut, nb, reserve",
    [
        (StatutPret.EN_COURS, 1, False),  # déjà prolongé
        (StatutPret.EN_COURS, 0, True),  # réservé par un autre
        (StatutPret.EN_RETARD, 0, False),  # en retard
        (StatutPret.DEMANDE, 0, False),  # pas encore validé
    ],
)
def test_rm4_prolongation_refusee(statut, nb, reserve):
    with pytest.raises(RegleMetierError) as exc:
        regles.verifier_prolongation(statut, nb, reserve)
    assert exc.value.code == "RM4"


# --- RM8 : automates (couverture de toutes les transitions) -----------------------------------------

TRANSITIONS_VALIDES = [(a, c) for a, cibles in regles.TRANSITIONS_PRET.items() for c in cibles]
TRANSITIONS_INVALIDES = [
    (a, c) for a in StatutPret for c in StatutPret if c not in regles.TRANSITIONS_PRET[a]
]


@pytest.mark.parametrize("actuel, cible", TRANSITIONS_VALIDES)
def test_rm8_transitions_pret_valides(actuel, cible):
    regles.verifier_transition_pret(actuel, cible)


@pytest.mark.parametrize("actuel, cible", TRANSITIONS_INVALIDES)
def test_rm8_transitions_pret_invalides(actuel, cible):
    with pytest.raises(RegleMetierError) as exc:
        regles.verifier_transition_pret(actuel, cible)
    assert exc.value.code == "RM8"


def test_rm8_nombre_de_transitions():
    assert len(TRANSITIONS_VALIDES) == 5
    assert len(TRANSITIONS_INVALIDES) == 25 - 5


@pytest.mark.parametrize(
    "actuel, cible, autorise",
    [
        (StatutReservation.EN_ATTENTE, StatutReservation.DISPONIBLE, True),
        (StatutReservation.EN_ATTENTE, StatutReservation.ANNULEE, True),
        (StatutReservation.DISPONIBLE, StatutReservation.HONOREE, True),
        (StatutReservation.DISPONIBLE, StatutReservation.EXPIREE, True),
        (StatutReservation.EN_ATTENTE, StatutReservation.HONOREE, False),
        (StatutReservation.HONOREE, StatutReservation.ANNULEE, False),
        (StatutReservation.EXPIREE, StatutReservation.DISPONIBLE, False),
    ],
)
def test_rm8_transitions_reservation(actuel, cible, autorise):
    if autorise:
        regles.verifier_transition_reservation(actuel, cible)
    else:
        with pytest.raises(RegleMetierError):
            regles.verifier_transition_reservation(actuel, cible)


@pytest.mark.parametrize(
    "echeance, jour, attendu",
    [(None, date(2026, 1, 1), False), (date(2026, 1, 10), date(2026, 1, 10), False),
     (date(2026, 1, 10), date(2026, 1, 11), True)],
)
def test_est_en_retard(echeance, jour, attendu):
    assert regles.est_en_retard(echeance, jour) is attendu
