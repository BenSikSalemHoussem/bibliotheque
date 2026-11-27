"""API catalogue : livres, catégories, auteurs, exemplaires."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.integrations import openlibrary
from app.models import Auteur, Categorie, Exemplaire, Utilisateur
from app.schemas import (
    AuteurEntree,
    AuteurSortie,
    CategorieEntree,
    CategorieSortie,
    ExemplaireEntree,
    ExemplaireMaj,
    ExemplaireSortie,
    LivreEntree,
    LivreMaj,
    LivreSortie,
    PageLivres,
)
from app.securite import personnel
from app.services import catalogue as service
from app.services.regles import isbn13_valide

router = APIRouter(prefix="/api", tags=["Catalogue"])


# --- Livres ---------------------------------------------------------------------------


@router.get("/livres", response_model=PageLivres)
def rechercher(
    q: str | None = Query(default=None, max_length=100),
    categorie_id: int | None = None,
    page: int = Query(default=1, ge=1, le=10_000),  # [DR5] évite le dépassement d'entier SQL
    taille: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    total, resultats = service.rechercher_livres(db, q, categorie_id, page, taille)
    return {"total": total, "page": page, "taille": taille, "resultats": resultats}


@router.get("/livres/{livre_id}", response_model=LivreSortie)
def detail_livre(livre_id: int, db: Session = Depends(get_db)):
    return service.vers_dict(db, service.obtenir_livre(db, livre_id))


@router.post("/livres", response_model=LivreSortie, status_code=201)
def creer_livre(
    donnees: LivreEntree, db: Session = Depends(get_db), acteur: Utilisateur = Depends(personnel)
):
    return service.vers_dict(db, service.creer_livre(db, donnees, acteur))


@router.patch("/livres/{livre_id}", response_model=LivreSortie)
def modifier_livre(
    livre_id: int,
    donnees: LivreMaj,
    db: Session = Depends(get_db),
    acteur: Utilisateur = Depends(personnel),
):
    return service.vers_dict(db, service.modifier_livre(db, livre_id, donnees, acteur))


@router.delete("/livres/{livre_id}", status_code=204)
def supprimer_livre(
    livre_id: int,
    db: Session = Depends(get_db),
    acteur: Utilisateur = Depends(personnel),  # [V05 corrigé] réservé au personnel
):
    service.supprimer_livre(db, livre_id, acteur)
    return Response(status_code=204)


@router.get("/openlibrary/{isbn}", tags=["Intégration"])
def infos_openlibrary(isbn: str, _: Utilisateur = Depends(personnel)):
    """Interroge le service tiers Open Library pour pré-remplir une fiche livre."""
    if not isbn13_valide(isbn):
        raise HTTPException(422, "ISBN-13 invalide")
    infos = openlibrary.chercher_par_isbn(isbn)
    if infos is None:
        raise HTTPException(404, "Livre inconnu d'Open Library")
    return infos


# --- Catégories -------------------------------------------------------------------------


@router.get("/categories", response_model=list[CategorieSortie])
def lister_categories(db: Session = Depends(get_db)):
    return db.scalars(select(Categorie).order_by(Categorie.nom)).all()


@router.post("/categories", response_model=CategorieSortie, status_code=201)
def creer_categorie(
    donnees: CategorieEntree, db: Session = Depends(get_db), acteur=Depends(personnel)
):
    return service.creer_categorie(db, donnees.nom, acteur)


@router.put("/categories/{categorie_id}", response_model=CategorieSortie)
def modifier_categorie(
    categorie_id: int,
    donnees: CategorieEntree,
    db: Session = Depends(get_db),
    acteur=Depends(personnel),
):
    return service.modifier_categorie(db, categorie_id, donnees.nom, acteur)


@router.delete("/categories/{categorie_id}", status_code=204)
def supprimer_categorie(categorie_id: int, db: Session = Depends(get_db), acteur=Depends(personnel)):
    service.supprimer_categorie(db, categorie_id, acteur)
    return Response(status_code=204)


# --- Auteurs ------------------------------------------------------------------------------


@router.get("/auteurs", response_model=list[AuteurSortie])
def lister_auteurs(
    q: str | None = Query(default=None, max_length=100), db: Session = Depends(get_db)
):
    requete = select(Auteur).order_by(Auteur.nom).limit(200)
    if q:
        requete = requete.where(Auteur.nom.ilike(f"%{q}%"))
    return db.scalars(requete).all()


@router.post("/auteurs", response_model=AuteurSortie, status_code=201)
def creer_auteur(donnees: AuteurEntree, db: Session = Depends(get_db), acteur=Depends(personnel)):
    return service.creer_auteur(db, donnees.nom, acteur)


@router.put("/auteurs/{auteur_id}", response_model=AuteurSortie)
def modifier_auteur(
    auteur_id: int, donnees: AuteurEntree, db: Session = Depends(get_db), acteur=Depends(personnel)
):
    return service.modifier_auteur(db, auteur_id, donnees.nom, acteur)


@router.delete("/auteurs/{auteur_id}", status_code=204)
def supprimer_auteur(auteur_id: int, db: Session = Depends(get_db), acteur=Depends(personnel)):
    service.supprimer_auteur(db, auteur_id, acteur)
    return Response(status_code=204)


# --- Exemplaires ---------------------------------------------------------------------------


@router.get("/exemplaires", response_model=list[ExemplaireSortie])
def lister_exemplaires(livre_id: int | None = None, db: Session = Depends(get_db)):
    requete = select(Exemplaire).order_by(Exemplaire.id).limit(500)
    if livre_id is not None:
        requete = requete.where(Exemplaire.livre_id == livre_id)
    return db.scalars(requete).all()


@router.post("/exemplaires", response_model=ExemplaireSortie, status_code=201)
def creer_exemplaire(
    donnees: ExemplaireEntree, db: Session = Depends(get_db), acteur=Depends(personnel)
):
    return service.creer_exemplaire(db, donnees.livre_id, donnees.code_barre, acteur)


@router.patch("/exemplaires/{exemplaire_id}", response_model=ExemplaireSortie)
def modifier_exemplaire(
    exemplaire_id: int,
    donnees: ExemplaireMaj,
    db: Session = Depends(get_db),
    acteur=Depends(personnel),
):
    return service.changer_statut_exemplaire(db, exemplaire_id, donnees.statut, acteur)


@router.delete("/exemplaires/{exemplaire_id}", status_code=204)
def supprimer_exemplaire(exemplaire_id: int, db: Session = Depends(get_db), acteur=Depends(personnel)):
    service.supprimer_exemplaire(db, exemplaire_id, acteur)
    return Response(status_code=204)
