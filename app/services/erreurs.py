"""Exceptions de la couche métier, traduites en codes HTTP par app/main.py."""

from app.services.regles import RegleMetierError

__all__ = ["RegleMetierError", "NonTrouve", "Interdit", "ServiceExterneIndisponible"]


class NonTrouve(Exception):
    """Ressource inexistante (HTTP 404)."""


class Interdit(Exception):
    """Action non autorisée pour cet utilisateur (HTTP 403)."""


class ServiceExterneIndisponible(Exception):
    """Le service tiers (Open Library) ne répond pas (HTTP 503)."""
