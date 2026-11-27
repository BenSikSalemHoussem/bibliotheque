"""Point d'entrée de l'application BiblioTech (FastAPI)."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app import config, database
from app.api import admin, auth, catalogue, prets
from app.services.erreurs import Interdit, NonTrouve, ServiceExterneIndisponible
from app.services.regles import RegleMetierError
from app.services.utilisateurs import creer_admin_initial
from app.web import routes as web

journal = logging.getLogger("bibliotech")

# [V09 corrigé] En-têtes de sécurité ajoutés à toutes les réponses.
CSP_APPLICATION = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "form-action 'self'; frame-ancestors 'none'; base-uri 'self'; object-src 'none'"
)
# La documentation Swagger (/docs) charge son code depuis cdn.jsdelivr.net avec un script en ligne.
CSP_DOCUMENTATION = (
    "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' https://cdn.jsdelivr.net; img-src 'self' data: https://fastapi.tiangolo.com; "
    "frame-ancestors 'none'; base-uri 'self'; object-src 'none'"
)
ENTETES_SECURITE = {
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


@asynccontextmanager
async def cycle_de_vie(_: FastAPI):
    database.init_db()
    with database.SessionLocal() as db:
        creer_admin_initial(db)
    yield


async def entetes_de_securite(request: Request, call_next):
    reponse = await call_next(request)
    documentation = request.url.path in ("/docs", "/redoc")
    reponse.headers["Content-Security-Policy"] = CSP_DOCUMENTATION if documentation else CSP_APPLICATION
    if not documentation:  # la page Swagger charge des ressources d'un CDN
        reponse.headers["Cross-Origin-Embedder-Policy"] = "require-corp"
    for nom, valeur in ENTETES_SECURITE.items():
        reponse.headers[nom] = valeur
    if not request.url.path.startswith("/static/"):
        reponse.headers["Cache-Control"] = "no-store"
    return reponse


async def erreur_interne(request: Request, exc: Exception):
    # [V11 corrigé] Détail journalisé côté serveur, message générique côté client.
    journal.exception("Erreur interne sur %s %s", request.method, request.url.path)
    return JSONResponse({"detail": "Erreur interne du serveur."}, status_code=500)


async def regle_metier(_: Request, exc: RegleMetierError):
    return JSONResponse({"detail": exc.message, "regle": exc.code}, status_code=409)


def reponse_simple(code: int):
    async def gestionnaire(_: Request, exc: Exception):
        return JSONResponse({"detail": str(exc)}, status_code=code)

    return gestionnaire


def sante():
    return {"statut": "ok"}


def creer_app() -> FastAPI:
    app = FastAPI(
        title="BiblioTech",
        description="Gestion de bibliothèque : projet qualité logicielle ISO/IEC 25010",
        version="2.0.0",
        debug=config.DEBUG,  # [V11 corrigé] False par défaut
        lifespan=cycle_de_vie,
    )
    app.middleware("http")(entetes_de_securite)  # [V09 corrigé]
    app.add_exception_handler(Exception, erreur_interne)
    app.add_exception_handler(RegleMetierError, regle_metier)
    app.add_exception_handler(NonTrouve, reponse_simple(404))
    app.add_exception_handler(Interdit, reponse_simple(403))
    app.add_exception_handler(ServiceExterneIndisponible, reponse_simple(503))
    app.add_api_route("/sante", sante, methods=["GET"], tags=["Supervision"])

    for module in (auth, catalogue, prets, admin, web):
        app.include_router(module.router)
    app.mount(
        "/static",
        StaticFiles(directory=str(Path(__file__).resolve().parent / "static")),
        name="static",
    )
    return app


app = creer_app()
