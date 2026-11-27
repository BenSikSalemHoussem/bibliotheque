"""Service catalogue : livres, catégories, auteurs, exemplaires, recherche."""

from sqlalchemy import case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.audit import journaliser
from app.models import (
    Auteur,
    Categorie,
    Exemplaire,
    Livre,
    Pret,
    StatutExemplaire,
    StatutPret,
    Utilisateur,
)
from app.schemas import LivreEntree, LivreMaj
from app.services.erreurs import NonTrouve
from app.services.regles import RegleMetierError, isbn13_valide

STATUTS_PRET_ACTIFS = (StatutPret.DEMANDE, StatutPret.EN_COURS, StatutPret.EN_RETARD)


# --- Recherche (entité à fort volume) ---------------------------------------------


def _motif_like(texte: str) -> str:
    """Motif LIKE où %, _ et \\ saisis par l'utilisateur sont des caractères ordinaires."""
    echappe = texte.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{echappe}%"


def rechercher_livres(
    db: Session, q: str | None, categorie_id: int | None, page: int, taille: int
) -> tuple[int, list[dict]]:
    """Recherche par titre ou ISBN, filtre par catégorie, pagination.

    [V01 corrigé] Requête construite avec l'ORM : le texte saisi est toujours
    transmis comme paramètre lié, jamais interprété comme du SQL.
    [Q01 corrigé] Auteurs et catégorie chargés en 2 requêtes groupées, disponibilités
    calculées en une requête agrégée (au lieu de 4 requêtes par livre).
    """
    filtres = []
    if q:
        motif = _motif_like(q)
        filtres.append(or_(Livre.titre.ilike(motif, escape="\\"), Livre.isbn.like(motif, escape="\\")))
    if categorie_id is not None:
        filtres.append(Livre.categorie_id == categorie_id)

    total = db.scalar(select(func.count()).select_from(Livre).where(*filtres))
    livres = db.scalars(
        select(Livre)
        .where(*filtres)
        .options(selectinload(Livre.auteurs), joinedload(Livre.categorie))
        .order_by(Livre.titre, Livre.id)
        .limit(taille)
        .offset((page - 1) * taille)
    ).all()

    compteurs = {
        livre_id: (nb, dispo)
        for livre_id, nb, dispo in db.execute(
            select(
                Exemplaire.livre_id,
                func.count(),
                func.sum(case((Exemplaire.statut == StatutExemplaire.DISPONIBLE, 1), else_=0)),
            )
            .where(Exemplaire.livre_id.in_([livre.id for livre in livres]))
            .group_by(Exemplaire.livre_id)
        )
    }
    resultats = []
    for livre in livres:
        nb, dispo = compteurs.get(livre.id, (0, 0))
        resultats.append(
            {
                "id": livre.id,
                "isbn": livre.isbn,
                "titre": livre.titre,
                "annee": livre.annee,
                "resume": None,
                "categorie": livre.categorie,
                "auteurs": list(livre.auteurs),
                "nb_exemplaires": nb,
                "nb_disponibles": int(dispo or 0),
            }
        )
    return total, resultats


def vers_dict(db: Session, livre: Livre) -> dict:
    nb_total = sum(1 for _ in livre.exemplaires)
    nb_dispo = sum(1 for e in livre.exemplaires if e.statut == StatutExemplaire.DISPONIBLE)
    return {
        "id": livre.id,
        "isbn": livre.isbn,
        "titre": livre.titre,
        "annee": livre.annee,
        "resume": livre.resume,
        "categorie": livre.categorie,
        "auteurs": list(livre.auteurs),
        "nb_exemplaires": nb_total,
        "nb_disponibles": nb_dispo,
    }


# --- Livres (CRUD) ----------------------------------------------------------------


def obtenir_livre(db: Session, livre_id: int) -> Livre:
    livre = db.get(Livre, livre_id)
    if livre is None:
        raise NonTrouve(f"Livre {livre_id} introuvable")
    return livre


def _charger_auteurs(db: Session, ids: list[int]) -> list[Auteur]:
    auteurs = list(db.scalars(select(Auteur).where(Auteur.id.in_(ids)))) if ids else []
    if len(auteurs) != len(set(ids)):
        raise NonTrouve("Auteur introuvable")
    return auteurs


def _verifier_categorie(db: Session, categorie_id: int | None) -> None:
    if categorie_id is not None and db.get(Categorie, categorie_id) is None:
        raise NonTrouve(f"Catégorie {categorie_id} introuvable")


def creer_livre(db: Session, donnees: LivreEntree, acteur: Utilisateur) -> Livre:
    # RM6 : ISBN-13 valide et unique
    if not isbn13_valide(donnees.isbn):
        raise RegleMetierError("RM6", "ISBN-13 invalide (13 chiffres, préfixe 978/979, clé).")
    if db.scalar(select(Livre.id).where(Livre.isbn == donnees.isbn)) is not None:
        raise RegleMetierError("RM6", "Un livre avec cet ISBN existe déjà.")
    _verifier_categorie(db, donnees.categorie_id)
    livre = Livre(
        isbn=donnees.isbn,
        titre=donnees.titre,
        annee=donnees.annee,
        resume=donnees.resume,
        categorie_id=donnees.categorie_id,
        auteurs=_charger_auteurs(db, donnees.auteur_ids),
    )
    db.add(livre)
    db.flush()
    journaliser(db, "LIVRE_CREATION", acteur.id, f"livre:{livre.id}", donnees.isbn)
    db.commit()
    return livre


def modifier_livre(db: Session, livre_id: int, donnees: LivreMaj, acteur: Utilisateur) -> Livre:
    livre = obtenir_livre(db, livre_id)
    champs = donnees.model_dump(exclude_unset=True)
    if "categorie_id" in champs:
        _verifier_categorie(db, champs["categorie_id"])
    if "auteur_ids" in champs:
        livre.auteurs = _charger_auteurs(db, champs.pop("auteur_ids") or [])
    for cle, valeur in champs.items():
        setattr(livre, cle, valeur)
    journaliser(db, "LIVRE_MODIFICATION", acteur.id, f"livre:{livre.id}", ",".join(champs))
    db.commit()
    return livre


def _a_historique(db: Session, condition) -> bool:
    """[DR4 corrigé] Vrai si des prêts (même terminés) référencent ces exemplaires.
    Les supprimer violerait l'intégrité référentielle (erreur 500 en v1.0)."""
    return db.scalar(select(Pret.id).join(Exemplaire).where(condition).limit(1)) is not None


def supprimer_livre(db: Session, livre_id: int, acteur: Utilisateur) -> None:
    livre = obtenir_livre(db, livre_id)
    actifs = db.scalar(
        select(func.count())
        .select_from(Pret)
        .join(Exemplaire)
        .where(Exemplaire.livre_id == livre_id, Pret.statut.in_(STATUTS_PRET_ACTIFS))
    )
    if actifs:
        raise RegleMetierError("RM3", "Suppression impossible : des prêts sont en cours.")
    if _a_historique(db, Exemplaire.livre_id == livre_id):
        raise RegleMetierError(
            "INTEGRITE",
            "Suppression impossible : le livre a un historique de prêts à conserver. "
            "Retirez plutôt ses exemplaires (statut PERDU).",
        )
    journaliser(db, "LIVRE_SUPPRESSION", acteur.id, f"livre:{livre.id}", livre.isbn)
    db.delete(livre)
    db.commit()


# --- Catégories / auteurs ----------------------------------------------------------


def creer_categorie(db: Session, nom: str, acteur: Utilisateur) -> Categorie:
    categorie = Categorie(nom=nom)
    db.add(categorie)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise RegleMetierError("UNICITE", "Cette catégorie existe déjà.") from exc
    journaliser(db, "CATEGORIE_CREATION", acteur.id, f"categorie:{categorie.id}", nom)
    db.commit()
    return categorie


def modifier_categorie(db: Session, categorie_id: int, nom: str, acteur: Utilisateur) -> Categorie:
    categorie = db.get(Categorie, categorie_id)
    if categorie is None:
        raise NonTrouve("Catégorie introuvable")
    categorie.nom = nom
    journaliser(db, "CATEGORIE_MODIFICATION", acteur.id, f"categorie:{categorie_id}", nom)
    db.commit()
    return categorie


def supprimer_categorie(db: Session, categorie_id: int, acteur: Utilisateur) -> None:
    categorie = db.get(Categorie, categorie_id)
    if categorie is None:
        raise NonTrouve("Catégorie introuvable")
    if categorie.livres:
        raise RegleMetierError("INTEGRITE", "Catégorie utilisée par des livres.")
    journaliser(db, "CATEGORIE_SUPPRESSION", acteur.id, f"categorie:{categorie_id}", categorie.nom)
    db.delete(categorie)
    db.commit()


def creer_auteur(db: Session, nom: str, acteur: Utilisateur) -> Auteur:
    auteur = Auteur(nom=nom)
    db.add(auteur)
    db.flush()
    journaliser(db, "AUTEUR_CREATION", acteur.id, f"auteur:{auteur.id}", nom)
    db.commit()
    return auteur


def modifier_auteur(db: Session, auteur_id: int, nom: str, acteur: Utilisateur) -> Auteur:
    auteur = db.get(Auteur, auteur_id)
    if auteur is None:
        raise NonTrouve("Auteur introuvable")
    auteur.nom = nom
    journaliser(db, "AUTEUR_MODIFICATION", acteur.id, f"auteur:{auteur_id}", nom)
    db.commit()
    return auteur


def supprimer_auteur(db: Session, auteur_id: int, acteur: Utilisateur) -> None:
    auteur = db.get(Auteur, auteur_id)
    if auteur is None:
        raise NonTrouve("Auteur introuvable")
    journaliser(db, "AUTEUR_SUPPRESSION", acteur.id, f"auteur:{auteur_id}", auteur.nom)
    db.delete(auteur)
    db.commit()


# --- Exemplaires ---------------------------------------------------------------------


def obtenir_exemplaire(db: Session, exemplaire_id: int) -> Exemplaire:
    exemplaire = db.get(Exemplaire, exemplaire_id)
    if exemplaire is None:
        raise NonTrouve(f"Exemplaire {exemplaire_id} introuvable")
    return exemplaire


def creer_exemplaire(db: Session, livre_id: int, code_barre: str, acteur: Utilisateur) -> Exemplaire:
    obtenir_livre(db, livre_id)
    if db.scalar(select(Exemplaire.id).where(Exemplaire.code_barre == code_barre)) is not None:
        raise RegleMetierError("UNICITE", "Code-barres déjà utilisé.")
    exemplaire = Exemplaire(livre_id=livre_id, code_barre=code_barre)
    db.add(exemplaire)
    db.flush()
    journaliser(db, "EXEMPLAIRE_CREATION", acteur.id, f"exemplaire:{exemplaire.id}", code_barre)
    db.commit()
    return exemplaire


def changer_statut_exemplaire(
    db: Session, exemplaire_id: int, statut: StatutExemplaire, acteur: Utilisateur
) -> Exemplaire:
    exemplaire = obtenir_exemplaire(db, exemplaire_id)
    if exemplaire.statut == StatutExemplaire.PRETE or statut == StatutExemplaire.PRETE:
        raise RegleMetierError("RM8", "Le statut PRETE est géré uniquement par les prêts.")
    exemplaire.statut = statut
    journaliser(db, "EXEMPLAIRE_STATUT", acteur.id, f"exemplaire:{exemplaire_id}", statut.value)
    db.commit()
    return exemplaire


def supprimer_exemplaire(db: Session, exemplaire_id: int, acteur: Utilisateur) -> None:
    exemplaire = obtenir_exemplaire(db, exemplaire_id)
    if exemplaire.statut == StatutExemplaire.PRETE:
        raise RegleMetierError("RM3", "Exemplaire actuellement prêté.")
    if _a_historique(db, Exemplaire.id == exemplaire_id):
        raise RegleMetierError(
            "INTEGRITE", "Exemplaire avec historique de prêts : passez-le au statut PERDU."
        )
    journaliser(db, "EXEMPLAIRE_SUPPRESSION", acteur.id, f"exemplaire:{exemplaire_id}")
    db.delete(exemplaire)
    db.commit()
