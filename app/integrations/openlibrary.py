"""Client du service tiers Open Library (coexistence avec un système externe)."""

import logging

import requests

from app import config
from app.services.erreurs import ServiceExterneIndisponible

journal = logging.getLogger("bibliotech.openlibrary")


def chercher_par_isbn(isbn: str) -> dict | None:
    """Retourne titre, année et éditeurs d'un livre à partir de son ISBN.

    [V14 corrigé] Certificat TLS vérifié (comportement par défaut), délai maximum,
    erreurs journalisées et remontées sous forme d'une exception métier (HTTP 503)
    au lieu d'être avalées : la panne du service tiers est visible et maîtrisée.
    """
    try:
        reponse = requests.get(
            f"{config.OPENLIBRARY_URL}/isbn/{isbn}.json",
            timeout=config.OPENLIBRARY_TIMEOUT,
            headers={"User-Agent": "BiblioTech/2.0 (projet pedagogique)"},
        )
        if reponse.status_code == 404:
            return None
        reponse.raise_for_status()
        donnees = reponse.json()
    except (requests.RequestException, ValueError) as exc:
        journal.warning("Open Library indisponible pour %s : %s", isbn, exc)
        message = "Le service Open Library ne répond pas. Réessayez plus tard."
        raise ServiceExterneIndisponible(message) from exc
    return {
        "isbn": isbn,
        "titre": donnees.get("title"),
        "date_publication": donnees.get("publish_date"),
        "editeurs": donnees.get("publishers", []),
        "nb_pages": donnees.get("number_of_pages"),
    }
