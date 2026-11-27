"""Modèle de données (entités métier)."""

import enum
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def maintenant() -> datetime:
    return datetime.now()


class Role(enum.StrEnum):
    ADMIN = "ADMIN"
    BIBLIOTHECAIRE = "BIBLIOTHECAIRE"
    ADHERENT = "ADHERENT"


class StatutExemplaire(enum.StrEnum):
    DISPONIBLE = "DISPONIBLE"
    PRETE = "PRETE"
    PERDU = "PERDU"


class StatutPret(enum.StrEnum):
    DEMANDE = "DEMANDE"
    EN_COURS = "EN_COURS"
    EN_RETARD = "EN_RETARD"
    RENDU = "RENDU"
    ANNULE = "ANNULE"


class StatutReservation(enum.StrEnum):
    EN_ATTENTE = "EN_ATTENTE"
    DISPONIBLE = "DISPONIBLE"
    HONOREE = "HONOREE"
    ANNULEE = "ANNULEE"
    EXPIREE = "EXPIREE"


# Relation N-N Livre <-> Auteur
livre_auteur = Table(
    "livre_auteur",
    Base.metadata,
    Column("livre_id", ForeignKey("livres.id", ondelete="CASCADE"), primary_key=True),
    Column("auteur_id", ForeignKey("auteurs.id", ondelete="CASCADE"), primary_key=True),
)


class Utilisateur(Base):
    __tablename__ = "utilisateurs"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(120), unique=True)
    nom: Mapped[str] = mapped_column(String(120))
    mot_de_passe_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(Enum(Role), default=Role.ADHERENT)
    actif: Mapped[bool] = mapped_column(Boolean, default=True)
    echecs_connexion: Mapped[int] = mapped_column(Integer, default=0)
    bloque_jusqua: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime, default=maintenant)

    prets: Mapped[list["Pret"]] = relationship(back_populates="adherent")


class Categorie(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(80), unique=True)

    livres: Mapped[list["Livre"]] = relationship(back_populates="categorie")


class Auteur(Base):
    __tablename__ = "auteurs"

    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(120))

    livres: Mapped[list["Livre"]] = relationship(secondary=livre_auteur, back_populates="auteurs")


class Livre(Base):
    __tablename__ = "livres"

    id: Mapped[int] = mapped_column(primary_key=True)
    isbn: Mapped[str] = mapped_column(String(13), unique=True)
    titre: Mapped[str] = mapped_column(String(255), index=True)
    annee: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resume: Mapped[str | None] = mapped_column(Text, nullable=True)
    categorie_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), nullable=True)

    categorie: Mapped[Categorie | None] = relationship(back_populates="livres")
    auteurs: Mapped[list[Auteur]] = relationship(secondary=livre_auteur, back_populates="livres")
    exemplaires: Mapped[list["Exemplaire"]] = relationship(
        back_populates="livre", cascade="all, delete-orphan"
    )


class Exemplaire(Base):
    __tablename__ = "exemplaires"

    id: Mapped[int] = mapped_column(primary_key=True)
    livre_id: Mapped[int] = mapped_column(ForeignKey("livres.id", ondelete="CASCADE"), index=True)
    code_barre: Mapped[str] = mapped_column(String(40), unique=True)
    statut: Mapped[StatutExemplaire] = mapped_column(
        Enum(StatutExemplaire), default=StatutExemplaire.DISPONIBLE
    )

    livre: Mapped[Livre] = relationship(back_populates="exemplaires")
    prets: Mapped[list["Pret"]] = relationship(back_populates="exemplaire")


class Pret(Base):
    __tablename__ = "prets"

    id: Mapped[int] = mapped_column(primary_key=True)
    exemplaire_id: Mapped[int] = mapped_column(ForeignKey("exemplaires.id"), index=True)
    adherent_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"), index=True)
    statut: Mapped[StatutPret] = mapped_column(
        Enum(StatutPret), default=StatutPret.DEMANDE, index=True
    )
    date_demande: Mapped[datetime] = mapped_column(DateTime, default=maintenant)
    date_debut: Mapped[date | None] = mapped_column(Date, nullable=True)
    date_echeance: Mapped[date | None] = mapped_column(Date, nullable=True)
    date_retour: Mapped[date | None] = mapped_column(Date, nullable=True)
    prolongations: Mapped[int] = mapped_column(Integer, default=0)

    exemplaire: Mapped[Exemplaire] = relationship(back_populates="prets")
    adherent: Mapped[Utilisateur] = relationship(back_populates="prets")
    penalite: Mapped["Penalite | None"] = relationship(back_populates="pret", uselist=False)


class Reservation(Base):
    __tablename__ = "reservations"

    id: Mapped[int] = mapped_column(primary_key=True)
    livre_id: Mapped[int] = mapped_column(ForeignKey("livres.id", ondelete="CASCADE"))
    adherent_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    statut: Mapped[StatutReservation] = mapped_column(
        Enum(StatutReservation), default=StatutReservation.EN_ATTENTE
    )
    cree_le: Mapped[datetime] = mapped_column(DateTime, default=maintenant)

    livre: Mapped[Livre] = relationship()
    adherent: Mapped[Utilisateur] = relationship()


class Penalite(Base):
    __tablename__ = "penalites"

    id: Mapped[int] = mapped_column(primary_key=True)
    pret_id: Mapped[int] = mapped_column(ForeignKey("prets.id"), unique=True)
    adherent_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    montant: Mapped[float] = mapped_column(Float)
    payee: Mapped[bool] = mapped_column(Boolean, default=False)
    cree_le: Mapped[datetime] = mapped_column(DateTime, default=maintenant)

    pret: Mapped[Pret] = relationship(back_populates="penalite")


class JournalAudit(Base):
    __tablename__ = "journal_audit"

    id: Mapped[int] = mapped_column(primary_key=True)
    utilisateur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(60))
    cible: Mapped[str | None] = mapped_column(String(120), nullable=True)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    horodatage: Mapped[datetime] = mapped_column(DateTime, default=maintenant)
