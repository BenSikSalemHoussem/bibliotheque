"""Remplit la base avec des données de démonstration reproductibles.

Usage : python -m scripts.seed [--livres 10000] [--reset]

Comptes créés (mot de passe entre parenthèses) :
  admin@bibliotech.tn        (variable ADMIN_PASSWORD, sinon mot de passe aléatoire affiché au démarrage)
  biblio@bibliotech.tn       (Biblio#2026)
  adherent@bibliotech.tn     (Adherent#2026)
  adherent1..50@bibliotech.tn (Adherent#2026)
"""

import argparse
import random
from datetime import date, timedelta

from sqlalchemy import select

from app import database
from app.models import (
    Auteur,
    Categorie,
    Exemplaire,
    Livre,
    Pret,
    Role,
    StatutExemplaire,
    StatutPret,
    Utilisateur,
)
from app.securite import hacher_mot_de_passe
from app.services.regles import calculer_cle_isbn13, date_echeance
from app.services.utilisateurs import creer_admin_initial

CATEGORIES = [
    "Roman", "Science-fiction", "Policier", "Histoire", "Informatique", "Mathématiques",
    "Philosophie", "Jeunesse", "Poésie", "Économie", "Sciences", "Bande dessinée",
]
PRENOMS = ["Amine", "Sarra", "Yassine", "Leila", "Karim", "Nour", "Omar", "Ines", "Hedi", "Rim",
           "Victor", "Marie", "Albert", "Simone", "Jules", "George", "Émile", "Colette"]
NOMS = ["Ben Salah", "Trabelsi", "Hugo", "Camus", "Verne", "Sand", "Zola", "Duras", "Mahfouz",
        "Chebbi", "Gharbi", "Jaziri", "Messaoudi", "Bourguiba", "Lamine", "Haddad", "Kefi"]
MOTS = ["Voyage", "Nuit", "Mer", "Code", "Secret", "Jardin", "Étoile", "Ville", "Mémoire",
        "Algorithme", "Désert", "Silence", "Lumière", "Histoire", "Données", "Temps", "Île",
        "Chemin", "Rêve", "Machine", "Médina", "Olivier", "Printemps", "Vent", "Labyrinthe"]
COMPLEMENTS = ["du nord", "perdu", "de Carthage", "infini", "oublié", "en Python", "du soir",
               "des sables", "quantique", "de la médina", "sans fin", "pour débutants", "rouge"]

MOT_DE_PASSE_DEMO = {"biblio": "Biblio#2026", "adherent": "Adherent#2026"}


def creer_utilisateurs(db) -> list[Utilisateur]:
    creer_admin_initial(db)
    comptes = [("biblio@bibliotech.tn", "Bibliothécaire Démo", Role.BIBLIOTHECAIRE, "biblio"),
               ("adherent@bibliotech.tn", "Adhérent Démo", Role.ADHERENT, "adherent")]
    comptes += [(f"adherent{i}@bibliotech.tn", f"Adhérent {i}", Role.ADHERENT, "adherent")
                for i in range(1, 51)]
    hashs = {cle: hacher_mot_de_passe(mdp) for cle, mdp in MOT_DE_PASSE_DEMO.items()}
    for email, nom, role, cle in comptes:
        if db.scalar(select(Utilisateur.id).where(Utilisateur.email == email)) is None:
            db.add(Utilisateur(email=email, nom=nom, role=role, mot_de_passe_hash=hashs[cle]))
    db.commit()
    return list(db.scalars(select(Utilisateur).where(Utilisateur.role == Role.ADHERENT)))


def creer_catalogue(db, rng: random.Random, nb_livres: int) -> None:
    categories = [Categorie(nom=n) for n in CATEGORIES]
    db.add_all(categories)
    auteurs = [Auteur(nom=f"{rng.choice(PRENOMS)} {rng.choice(NOMS)}") for _ in range(800)]
    db.add_all(auteurs)
    db.flush()
    for i in range(nb_livres):
        titre = f"{rng.choice(MOTS)} {rng.choice(COMPLEMENTS)}"
        if rng.random() < 0.5:
            titre += f" {rng.choice(['I', 'II', 'III', 'IV'])}"
        livre = Livre(
            isbn=calculer_cle_isbn13(f"978{i:09d}"),
            titre=f"{titre} ({i + 1})",
            annee=rng.randint(1950, 2026),
            categorie=rng.choice(categories),
            auteurs=rng.sample(auteurs, rng.choice([1, 1, 1, 2])),
        )
        livre.exemplaires = [
            Exemplaire(code_barre=f"EX{i:06d}-{n}") for n in range(rng.randint(1, 3))
        ]
        db.add(livre)
        if i % 2000 == 1999:
            db.flush()
    db.commit()


def creer_prets(db, rng: random.Random, adherents: list[Utilisateur]) -> None:
    """Quelques prêts historiques pour alimenter le tableau de bord."""
    exemplaires = list(db.scalars(select(Exemplaire).limit(400)))
    aujourd_hui = date.today()
    for idx, exemplaire in enumerate(exemplaires[:300]):
        adherent = adherents[(idx + 2) % len(adherents)]
        debut = aujourd_hui - timedelta(days=rng.randint(1, 120))
        pret = Pret(exemplaire=exemplaire, adherent=adherent, date_debut=debut,
                    date_echeance=date_echeance(debut))
        if pret.date_echeance < aujourd_hui - timedelta(days=5):
            pret.statut, pret.date_retour = StatutPret.RENDU, pret.date_echeance
        elif idx % 25 == 0:
            pret.statut = StatutPret.EN_COURS
            exemplaire.statut = StatutExemplaire.PRETE
        else:
            pret.statut, pret.date_retour = StatutPret.RENDU, debut + timedelta(days=7)
        db.add(pret)
    db.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--livres", type=int, default=10_000)
    parser.add_argument("--reset", action="store_true", help="supprime et recrée les tables")
    args = parser.parse_args()

    if args.reset:
        from app import models  # noqa: F401

        database.Base.metadata.drop_all(bind=database.engine)
    database.init_db()
    rng = random.Random(42)  # données reproductibles
    with database.SessionLocal() as db:
        adherents = creer_utilisateurs(db)
        if db.scalar(select(Livre.id).limit(1)) is None:
            creer_catalogue(db, rng, args.livres)
            creer_prets(db, rng, adherents)
        nb = db.query(Livre).count()
    print(f"Base prête : {nb} livres, {len(adherents)} adhérents.")


if __name__ == "__main__":
    main()
