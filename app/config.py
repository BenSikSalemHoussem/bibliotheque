"""Configuration de l'application BiblioTech.

[V07 corrigé] Aucun secret dans le code : tout vient des variables d'environnement
(voir .env.exemple). En l'absence de SECRET_KEY, une clé aléatoire est générée au
démarrage (les sessions ne survivent alors pas à un redémarrage).
"""

import logging
import os
import secrets

journal = logging.getLogger("bibliotech")


def _drapeau(nom: str, defaut: str = "0") -> bool:
    return os.environ.get(nom, defaut).strip().lower() in ("1", "true", "oui", "yes")


# Base de données : SQLite par défaut, PostgreSQL via la variable DATABASE_URL.
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./bibliotech.db")

SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_urlsafe(48)
if "SECRET_KEY" not in os.environ:
    journal.warning("SECRET_KEY absente : clé aléatoire générée pour cette exécution.")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")  # mot de passe du compte admin initial

JWT_ALGORITHM = "HS256"
TOKEN_DURATION_MINUTES = int(os.environ.get("TOKEN_DURATION_MINUTES", "60"))
PBKDF2_ITERATIONS = int(os.environ.get("PBKDF2_ITERATIONS", "600000"))  # recommandation OWASP 2023

# Protection contre la force brute (V08)
MAX_ECHECS_CONNEXION = 5
DUREE_BLOCAGE_MINUTES = 15

# [V11 corrigé] Mode debug désactivé par défaut.
DEBUG = _drapeau("DEBUG")
# Cookie « Secure » : à activer dès que l'application est servie en HTTPS.
COOKIE_SECURE = _drapeau("COOKIE_SECURE")

# Règles métier (voir docs/02_regles_metier.md)
MAX_PRETS_ACTIFS = 3  # RM1
DUREE_PRET_JOURS = 14  # RM4
MAX_PROLONGATIONS = 1  # RM4
PENALITE_PAR_JOUR = 0.5  # RM5 (en dinars)
PENALITE_PLAFOND = 10.0  # RM5

OPENLIBRARY_URL = os.environ.get("OPENLIBRARY_URL", "https://openlibrary.org")
OPENLIBRARY_TIMEOUT = float(os.environ.get("OPENLIBRARY_TIMEOUT", "5"))
