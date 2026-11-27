"""Tests unitaires des fonctions d'authentification (comportement attendu dans toutes les versions)."""

import pytest
from fastapi import HTTPException

from app.models import Role, Utilisateur
from app.securite import creer_jeton, hacher_mot_de_passe, lire_jeton, verifier_mot_de_passe

pytestmark = pytest.mark.unit


def test_mot_de_passe_correct_verifie():
    h = hacher_mot_de_passe("Secret#2026")
    assert verifier_mot_de_passe("Secret#2026", h)


def test_mot_de_passe_faux_refuse():
    h = hacher_mot_de_passe("Secret#2026")
    assert not verifier_mot_de_passe("secret#2026", h)


def test_hash_ne_contient_pas_le_mot_de_passe():
    assert "Secret#2026" not in hacher_mot_de_passe("Secret#2026")


def test_jeton_aller_retour():
    u = Utilisateur(id=7, email="a@b.tn", nom="A", role=Role.BIBLIOTHECAIRE, mot_de_passe_hash="x")
    charge = lire_jeton(creer_jeton(u))
    assert charge["sub"] == "7"
    assert charge["role"] == "BIBLIOTHECAIRE"


def test_jeton_altere_refuse():
    u = Utilisateur(id=7, email="a@b.tn", nom="A", role=Role.ADHERENT, mot_de_passe_hash="x")
    jeton = creer_jeton(u)
    with pytest.raises(HTTPException) as exc:
        lire_jeton(jeton[:-2] + ("A" if jeton[-2] != "A" else "B") + jeton[-1])
    assert exc.value.status_code == 401
