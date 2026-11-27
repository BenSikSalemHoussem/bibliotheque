"""Interface web (rendu serveur Jinja2)."""

import hmac
import secrets
from datetime import date
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.database import get_db
from app.models import (
    Categorie,
    Exemplaire,
    JournalAudit,
    Role,
    StatutExemplaire,
    StatutPret,
    Utilisateur,
)
from app.securite import COOKIE_NAME, creer_jeton, utilisateur_optionnel
from app.services import catalogue, prets, reservations, tableau_de_bord
from app.services import utilisateurs as service_utilisateurs
from app.services.erreurs import Interdit, NonTrouve
from app.services.regles import RegleMetierError

templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))
CSRF_COOKIE = "csrf_token"


async def verifier_csrf(request: Request) -> None:
    """[V17 corrigé] Jeton anti-CSRF (double soumission) exigé sur tout formulaire POST :
    le champ caché du formulaire doit être égal au cookie posé à l'affichage de la page."""
    if request.method != "POST":
        return
    formulaire = await request.form()
    recu = str(formulaire.get("csrf_token", ""))
    attendu = request.cookies.get(CSRF_COOKIE, "")
    if not attendu or not hmac.compare_digest(attendu, recu):
        raise HTTPException(403, "Jeton anti-CSRF absent ou invalide : rechargez la page.")


router = APIRouter(include_in_schema=False, dependencies=[Depends(verifier_csrf)])

PERSONNEL = (Role.ADMIN, Role.BIBLIOTHECAIRE)


class FiltreInvalide(ValueError):
    pass


def entier_ou_none(valeur: str | None) -> int | None:
    """Un champ vide (« Toutes ») vaut None ; une valeur non numérique est refusée (DR6)."""
    if not valeur:
        return None
    if not valeur.isdigit() or len(valeur) > 9:  # 9 chiffres : pas de dépassement d'entier SQL
        raise FiltreInvalide("Filtre de catégorie invalide.")
    return int(valeur)


def date_ou_none(valeur: str | None) -> date | None:
    try:
        return date.fromisoformat(valeur) if valeur else None
    except ValueError as exc:
        raise FiltreInvalide("Date invalide (format attendu AAAA-MM-JJ).") from exc


def page(request: Request, nom: str, utilisateur: Utilisateur | None, code: int = 200, **ctx):
    jeton = request.cookies.get(CSRF_COOKIE) or secrets.token_urlsafe(32)
    contexte = {
        "utilisateur": utilisateur,
        "msg": request.query_params.get("msg"),
        "err": request.query_params.get("err"),
        "csrf_token": jeton,
        **ctx,
    }
    reponse = templates.TemplateResponse(request, nom, contexte, status_code=code)
    if CSRF_COOKIE not in request.cookies:
        reponse.set_cookie(CSRF_COOKIE, jeton, httponly=True, samesite="strict", secure=config.COOKIE_SECURE)
    return reponse


def rediriger(url: str, msg: str | None = None, err: str | None = None) -> RedirectResponse:
    if msg:
        url += ("&" if "?" in url else "?") + "msg=" + quote(msg)
    if err:
        url += ("&" if "?" in url else "?") + "err=" + quote(err)
    return RedirectResponse(url, status_code=303)


def acces_refuse(utilisateur: Utilisateur | None, roles: tuple[Role, ...]) -> RedirectResponse | None:
    if utilisateur is None:
        return rediriger("/connexion", err="Veuillez vous connecter.")
    if utilisateur.role not in roles:
        return rediriger("/catalogue", err="Accès refusé pour votre rôle.")
    return None


def executer(action, url_retour: str, message: str) -> RedirectResponse:
    """Exécute une action métier et redirige avec un message de succès ou d'erreur."""
    try:
        action()
    except (RegleMetierError, NonTrouve, Interdit) as exc:
        return rediriger(url_retour, err=getattr(exc, "message", str(exc)))
    return rediriger(url_retour, msg=message)


# --- Connexion ----------------------------------------------------------------------------


@router.get("/")
def accueil():
    return RedirectResponse("/catalogue", status_code=303)


@router.get("/connexion", response_class=HTMLResponse)
def connexion_form(request: Request, utilisateur=Depends(utilisateur_optionnel)):
    return page(request, "connexion.html", utilisateur)


@router.post("/connexion")
def connexion(
    request: Request,
    email: str = Form(...),
    mot_de_passe: str = Form(...),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    try:
        utilisateur = service_utilisateurs.authentifier(db, email, mot_de_passe, ip)
    except service_utilisateurs.CompteBloque as exc:
        return page(request, "connexion.html", None, code=429, erreur=str(exc), email=email)
    except service_utilisateurs.EchecConnexion as exc:
        return page(request, "connexion.html", None, code=401, erreur=str(exc), email=email)
    reponse = RedirectResponse("/catalogue", status_code=303)
    # [V10 corrigé] Cookie inaccessible au JavaScript (HttpOnly), non envoyé par les
    # sites tiers (SameSite=Lax), limité à la durée du jeton, Secure en HTTPS.
    reponse.set_cookie(
        COOKIE_NAME,
        creer_jeton(utilisateur),
        httponly=True,
        samesite="lax",
        secure=config.COOKIE_SECURE,
        max_age=config.TOKEN_DURATION_MINUTES * 60,
    )
    return reponse


@router.get("/deconnexion")
def deconnexion():
    reponse = rediriger("/connexion", msg="Vous êtes déconnecté.")
    reponse.delete_cookie(COOKIE_NAME)
    return reponse


# --- Catalogue -----------------------------------------------------------------------------


@router.get("/catalogue", response_class=HTMLResponse)
def catalogue_page(
    request: Request,
    q: str | None = Query(default=None, max_length=100),
    categorie: str | None = Query(default=None, alias="categorie_id"),  # validé par entier_ou_none
    page_num: int = Query(default=1, ge=1, le=10_000, alias="page"),  # [DR5] borne haute
    db: Session = Depends(get_db),
    utilisateur=Depends(utilisateur_optionnel),
):
    taille = 20
    try:
        categorie_id = entier_ou_none(categorie)
    except FiltreInvalide as exc:
        return page(request, "erreur.html", utilisateur, code=400, message=str(exc))
    total, livres = catalogue.rechercher_livres(db, q, categorie_id, page_num, taille)
    categories = db.scalars(select(Categorie).order_by(Categorie.nom)).all()
    return page(
        request,
        "catalogue.html",
        utilisateur,
        q=q or "",
        categorie_id=categorie_id,
        categories=categories,
        livres=livres,
        total=total,
        page=page_num,
        pages=max(1, -(-total // taille)),
    )


@router.get("/livres/{livre_id}", response_class=HTMLResponse)
def livre_page(
    request: Request, livre_id: int, db: Session = Depends(get_db), utilisateur=Depends(utilisateur_optionnel)
):
    try:
        livre = catalogue.obtenir_livre(db, livre_id)
    except NonTrouve:
        return page(request, "erreur.html", utilisateur, code=404, message="Livre introuvable.")
    return page(request, "livre.html", utilisateur, livre=livre, infos=catalogue.vers_dict(db, livre))


@router.post("/livres/{livre_id}/emprunter")
def emprunter(livre_id: int, db: Session = Depends(get_db), utilisateur=Depends(utilisateur_optionnel)):
    refus = acces_refuse(utilisateur, (Role.ADHERENT,))
    if refus:
        return refus
    exemplaire = db.scalar(
        select(Exemplaire).where(
            Exemplaire.livre_id == livre_id, Exemplaire.statut == StatutExemplaire.DISPONIBLE
        )
    )
    if exemplaire is None:
        return rediriger(f"/livres/{livre_id}", err="Aucun exemplaire disponible.")
    return executer(
        lambda: prets.creer_pret(db, utilisateur, exemplaire.id, None),
        f"/livres/{livre_id}",
        "Demande de prêt enregistrée.",
    )


@router.post("/livres/{livre_id}/reserver")
def reserver(livre_id: int, db: Session = Depends(get_db), utilisateur=Depends(utilisateur_optionnel)):
    refus = acces_refuse(utilisateur, (Role.ADHERENT,))
    if refus:
        return refus
    return executer(
        lambda: reservations.reserver(db, utilisateur, livre_id),
        f"/livres/{livre_id}",
        "Réservation enregistrée.",
    )


# --- Espace adhérent -------------------------------------------------------------------------


@router.get("/mes-prets", response_class=HTMLResponse)
def mes_prets(request: Request, db: Session = Depends(get_db), utilisateur=Depends(utilisateur_optionnel)):
    refus = acces_refuse(utilisateur, (Role.ADHERENT,))
    if refus:
        return refus
    return page(
        request,
        "mes_prets.html",
        utilisateur,
        prets=prets.lister_prets(db, utilisateur),
        reservations=reservations.lister_reservations(db, utilisateur),
        penalites=reservations.lister_penalites(db, utilisateur),
    )


@router.post("/prets/{pret_id}/prolonger")
def prolonger(pret_id: int, db: Session = Depends(get_db), utilisateur=Depends(utilisateur_optionnel)):
    refus = acces_refuse(utilisateur, (Role.ADHERENT, *PERSONNEL))
    if refus:
        return refus
    retour = "/mes-prets" if utilisateur.role == Role.ADHERENT else "/gestion"
    return executer(lambda: prets.prolonger_pret(db, pret_id, utilisateur), retour, "Prêt prolongé.")


@router.post("/prets/{pret_id}/annuler")
def annuler(pret_id: int, db: Session = Depends(get_db), utilisateur=Depends(utilisateur_optionnel)):
    refus = acces_refuse(utilisateur, (Role.ADHERENT, *PERSONNEL))
    if refus:
        return refus
    retour = "/mes-prets" if utilisateur.role == Role.ADHERENT else "/gestion"
    return executer(lambda: prets.annuler_pret(db, pret_id, utilisateur), retour, "Demande annulée.")


# --- Espace bibliothécaire ----------------------------------------------------------------------


@router.get("/gestion", response_class=HTMLResponse)
def gestion(request: Request, db: Session = Depends(get_db), utilisateur=Depends(utilisateur_optionnel)):
    refus = acces_refuse(utilisateur, PERSONNEL)
    if refus:
        return refus
    return page(
        request,
        "gestion.html",
        utilisateur,
        demandes=prets.lister_prets(db, utilisateur, StatutPret.DEMANDE),
        en_cours=prets.lister_prets(db, utilisateur, StatutPret.EN_COURS),
        en_retard=prets.lister_prets(db, utilisateur, StatutPret.EN_RETARD),
        penalites=[p for p in reservations.lister_penalites(db, utilisateur) if not p.payee],
    )


@router.post("/gestion/prets/{pret_id}/valider")
def valider(pret_id: int, db: Session = Depends(get_db), utilisateur=Depends(utilisateur_optionnel)):
    refus = acces_refuse(utilisateur, PERSONNEL)
    if refus:
        return refus
    return executer(lambda: prets.valider_pret(db, pret_id, utilisateur), "/gestion", "Prêt validé.")


@router.post("/gestion/prets/{pret_id}/retour")
def retour(pret_id: int, db: Session = Depends(get_db), utilisateur=Depends(utilisateur_optionnel)):
    refus = acces_refuse(utilisateur, PERSONNEL)
    if refus:
        return refus
    return executer(lambda: prets.retourner_pret(db, pret_id, utilisateur), "/gestion", "Retour enregistré.")


@router.post("/gestion/retards")
def retards(db: Session = Depends(get_db), utilisateur=Depends(utilisateur_optionnel)):
    refus = acces_refuse(utilisateur, PERSONNEL)
    if refus:
        return refus
    return executer(lambda: prets.marquer_retards(db, utilisateur), "/gestion", "Retards mis à jour.")


@router.post("/gestion/penalites/{penalite_id}/payer")
def payer(penalite_id: int, db: Session = Depends(get_db), utilisateur=Depends(utilisateur_optionnel)):
    refus = acces_refuse(utilisateur, PERSONNEL)
    if refus:
        return refus
    return executer(
        lambda: reservations.payer_penalite(db, penalite_id, utilisateur), "/gestion", "Pénalité encaissée."
    )


@router.get("/tableau-de-bord", response_class=HTMLResponse)
def tableau(
    request: Request,
    debut_txt: str | None = Query(default=None, alias="debut"),  # validés par date_ou_none
    fin_txt: str | None = Query(default=None, alias="fin"),
    categorie: str | None = Query(default=None, alias="categorie_id"),
    db: Session = Depends(get_db),
    utilisateur=Depends(utilisateur_optionnel),
):
    refus = acces_refuse(utilisateur, PERSONNEL)
    if refus:
        return refus
    try:
        debut, fin = date_ou_none(debut_txt), date_ou_none(fin_txt)
        categorie_id = entier_ou_none(categorie)
    except FiltreInvalide as exc:
        return page(request, "erreur.html", utilisateur, code=400, message=str(exc))
    return page(
        request,
        "tableau_de_bord.html",
        utilisateur,
        ind=tableau_de_bord.indicateurs(db, debut, fin, categorie_id),
        categories=db.scalars(select(Categorie).order_by(Categorie.nom)).all(),
        debut=debut,
        fin=fin,
        categorie_id=categorie_id,
    )


# --- Administration -------------------------------------------------------------------------------


@router.get("/admin/audit", response_class=HTMLResponse)
def audit(
    request: Request,
    action: str | None = Query(default=None, max_length=60),
    db: Session = Depends(get_db),
    utilisateur=Depends(utilisateur_optionnel),
):
    refus = acces_refuse(utilisateur, (Role.ADMIN,))
    if refus:
        return refus
    requete = select(JournalAudit).order_by(JournalAudit.id.desc()).limit(200)
    if action:
        requete = requete.where(JournalAudit.action == action)
    actions = db.scalars(select(JournalAudit.action).distinct().order_by(JournalAudit.action)).all()
    return page(
        request, "audit.html", utilisateur, entrees=db.scalars(requete).all(), actions=actions, action=action
    )
