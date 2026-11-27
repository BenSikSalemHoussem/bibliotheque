"""Schémas d'entrée/sortie de l'API (validation Pydantic)."""

import re
from datetime import date, datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

from app.models import (
    Role,
    StatutExemplaire,
    StatutPret,
    StatutReservation,
)


def verifier_robustesse(mot_de_passe: str) -> str:
    """[V16 corrigé] Politique minimale : 10 caractères, minuscule, majuscule, chiffre."""
    regles = [
        (len(mot_de_passe) >= 10, "au moins 10 caractères"),
        (re.search(r"[a-z]", mot_de_passe), "une minuscule"),
        (re.search(r"[A-Z]", mot_de_passe), "une majuscule"),
        (re.search(r"\d", mot_de_passe), "un chiffre"),
    ]
    manquants = [texte for ok, texte in regles if not ok]
    if manquants:
        raise ValueError("Mot de passe trop faible : il faut " + ", ".join(manquants) + ".")
    return mot_de_passe


MotDePasse = Annotated[str, Field(max_length=128), AfterValidator(verifier_robustesse)]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Authentification / utilisateurs -----------------------------------------


class Connexion(BaseModel):
    email: EmailStr
    mot_de_passe: str


class Jeton(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105 (type de jeton OAuth2, pas un secret)
    role: Role


class InscriptionAdherent(BaseModel):
    """[V15 corrigé] Pas de champ « role » : un champ inconnu envoyé par le client est ignoré,
    l'inscription publique crée toujours un ADHERENT."""

    email: EmailStr
    nom: str = Field(min_length=2, max_length=120)
    mot_de_passe: MotDePasse


class UtilisateurCreation(BaseModel):
    email: EmailStr
    nom: str = Field(min_length=2, max_length=120)
    mot_de_passe: MotDePasse
    role: Role


class UtilisateurMaj(BaseModel):
    nom: str | None = Field(default=None, min_length=2, max_length=120)
    role: Role | None = None
    actif: bool | None = None


class UtilisateurSortie(ORM):
    id: int
    email: str
    nom: str
    role: Role
    actif: bool


# --- Catalogue ---------------------------------------------------------------------


class CategorieEntree(BaseModel):
    nom: str = Field(min_length=2, max_length=80)


class CategorieSortie(ORM):
    id: int
    nom: str


class AuteurEntree(BaseModel):
    nom: str = Field(min_length=2, max_length=120)


class AuteurSortie(ORM):
    id: int
    nom: str


class LivreEntree(BaseModel):
    isbn: str
    titre: str = Field(min_length=1, max_length=255)
    annee: int | None = Field(default=None, ge=1400, le=2100)
    resume: str | None = Field(default=None, max_length=5000)
    categorie_id: int | None = None
    auteur_ids: list[int] = []


class LivreMaj(BaseModel):
    titre: str | None = Field(default=None, min_length=1, max_length=255)
    annee: int | None = Field(default=None, ge=1400, le=2100)
    resume: str | None = Field(default=None, max_length=5000)
    categorie_id: int | None = None
    auteur_ids: list[int] | None = None


class LivreSortie(ORM):
    id: int
    isbn: str
    titre: str
    annee: int | None
    resume: str | None = None
    categorie: CategorieSortie | None
    auteurs: list[AuteurSortie]
    nb_exemplaires: int = 0
    nb_disponibles: int = 0


class PageLivres(BaseModel):
    total: int
    page: int
    taille: int
    resultats: list[LivreSortie]


class ExemplaireEntree(BaseModel):
    livre_id: int
    code_barre: str = Field(min_length=3, max_length=40)


class ExemplaireMaj(BaseModel):
    statut: StatutExemplaire


class ExemplaireSortie(ORM):
    id: int
    livre_id: int
    code_barre: str
    statut: StatutExemplaire


# --- Prêts / réservations / pénalités -----------------------------------------


class PretEntree(BaseModel):
    exemplaire_id: int
    adherent_id: int | None = None  # rempli par le personnel ; ignoré pour un adhérent


class PretSortie(ORM):
    id: int
    exemplaire_id: int
    adherent_id: int
    statut: StatutPret
    date_demande: datetime
    date_debut: date | None
    date_echeance: date | None
    date_retour: date | None
    prolongations: int


class ReservationEntree(BaseModel):
    livre_id: int


class ReservationSortie(ORM):
    id: int
    livre_id: int
    adherent_id: int
    statut: StatutReservation
    cree_le: datetime


class PenaliteSortie(ORM):
    id: int
    pret_id: int
    adherent_id: int
    montant: float
    payee: bool


class AuditSortie(ORM):
    id: int
    utilisateur_id: int | None
    action: str
    cible: str | None
    details: str | None
    ip: str | None
    horodatage: datetime
