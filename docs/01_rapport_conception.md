# 1. Rapport de conception : BiblioTech

Application de gestion de bibliothèque développée pour le projet *Qualité logicielle et automatisation des tests* (norme ISO/IEC 25010).

## 1.1 Domaine et périmètre fonctionnel

BiblioTech gère le catalogue d'une médiathèque (livres, auteurs, catégories, exemplaires physiques), les prêts, les réservations et les pénalités de retard.

| Exigence minimale (cahier des charges §4) | Réalisation dans BiblioTech |
|---|---|
| Authentification et au moins 3 rôles | `ADMIN`, `BIBLIOTHECAIRE`, `ADHERENT` (matrice des droits au §1.5), jeton JWT (API) ou cookie (web) |
| Au moins 4 entités liées avec CRUD complet | 9 entités (§1.4). CRUD complet sur Livre, Catégorie, Auteur, Exemplaire et Utilisateur, avec relations 1-N et N-N |
| Au moins un workflow à statuts | Prêt : `DEMANDE → EN_COURS → (EN_RETARD) → RENDU` ou `ANNULE`. Réservation : `EN_ATTENTE → DISPONIBLE → HONOREE / EXPIREE / ANNULEE` |
| Tableau de bord | Prêts par statut, retards, taux d'occupation, 5 livres les plus empruntés, pénalités impayées. Filtres par période et par catégorie |
| Recherche sur une entité à fort volume | Catalogue de **10 000 livres** et 20 000 exemplaires : recherche par titre ou ISBN, filtre par catégorie, pagination |
| Journal d'audit | Table `journal_audit` : qui (utilisateur), quoi (action, cible, détails), quand (horodatage), d'où (IP) |
| Au moins 5 règles métier testables | **9 règles RM1 à RM9** (document 02) |

## 1.2 Choix techniques (justification)

| Couche | Choix | Justification |
|---|---|---|
| Backend | **Python 3.13, FastAPI** | Écosystème de test et d'analyse mature (pytest, Bandit, pip-audit). Validation automatique des entrées avec Pydantic. Documentation OpenAPI générée (`/docs`), utile pour les tests API |
| Frontend | **Rendu serveur Jinja2** + CSS | Pas de build JavaScript. Pages accessibles sans script. La politique CSP peut rester stricte (`script-src 'self'`) |
| Base de données | **SQLite** (développement, tests) / **PostgreSQL 17** (conteneur) | La même couche ORM (SQLAlchemy 2) tourne sur deux moteurs, ce qui sert de preuve de portabilité |
| Authentification | JWT HS256 (API) + cookie HttpOnly (web), PBKDF2-SHA256 | Bibliothèque standard (`hashlib`) pour le hachage, PyJWT pour les jetons |
| Conteneurisation | Docker + Docker Compose | Installation reproductible en une commande (portabilité, §6.8) |

## 1.3 Architecture en couches

```mermaid
flowchart TB
  subgraph Présentation
    WEB["app/web/routes.py<br/>pages HTML (Jinja2)"]
    API["app/api/*.py<br/>API REST JSON"]
  end
  subgraph Métier
    SRV["app/services/*.py<br/>catalogue, prêts, réservations,<br/>utilisateurs, tableau de bord"]
    REG["app/services/regles.py<br/>règles RM1..RM8 (fonctions pures)"]
  end
  subgraph Transverse
    SEC["app/securite.py<br/>hachage, JWT, contrôle des rôles"]
    AUD["app/audit.py<br/>journal d'audit"]
  end
  subgraph Données
    MOD["app/models.py<br/>modèle SQLAlchemy"]
    DB[("SQLite / PostgreSQL")]
  end
  EXT["Open Library<br/>(API externe)"]
  INT["app/integrations/openlibrary.py"]
  WEB --> SRV
  API --> SRV
  WEB & API --> SEC
  SRV --> REG
  SRV --> AUD
  SRV --> MOD --> DB
  API --> INT --> EXT
```

**Principes.**
- Les routes ne contiennent pas de logique métier : elles appellent un service.
- Les règles métier sont des **fonctions pures** (`regles.py`). On les teste sans base de données.
- Les services lèvent des exceptions métier (`RegleMetierError`, `NonTrouve`, `Interdit`, `ServiceExterneIndisponible`). `main.py` les traduit en codes HTTP : 409, 404, 403 et 503.
- Chaque action sensible est écrite dans le journal d'audit **dans la même transaction** que l'action elle-même.

**Arborescence.**

```
app/          code de l'application (≈ 2 600 lignes Python + gabarits)
  api/        routes REST          services/   logique métier
  web/        routes HTML          templates/  pages Jinja2
  integrations/  client Open Library
tests/        unit/ integration/ api/ e2e/ perf/ reliability/ security/
scripts/      seed.py (données), campagne.py (campagne de tests), verifications_dast.py
reports/      avant/ (v1.0 vulnérable), apres/ (v2.0 corrigée), portabilite/
docs/         documents du projet (ce dossier)
```

## 1.4 Modèle de données

```mermaid
erDiagram
  UTILISATEUR ||--o{ PRET : "emprunte"
  UTILISATEUR ||--o{ RESERVATION : "réserve"
  UTILISATEUR ||--o{ PENALITE : "doit"
  UTILISATEUR ||--o{ JOURNAL_AUDIT : "agit"
  CATEGORIE ||--o{ LIVRE : "classe"
  LIVRE }o--o{ AUTEUR : "écrit par (livre_auteur)"
  LIVRE ||--o{ EXEMPLAIRE : "possède"
  LIVRE ||--o{ RESERVATION : "concerne"
  EXEMPLAIRE ||--o{ PRET : "est prêté"
  PRET ||--o| PENALITE : "génère"

  UTILISATEUR { int id PK
    string email UK
    string nom
    string mot_de_passe_hash
    enum role
    bool actif
    int echecs_connexion
    datetime bloque_jusqua }
  LIVRE { int id PK
    string isbn UK
    string titre
    int annee
    int categorie_id FK }
  EXEMPLAIRE { int id PK
    int livre_id FK
    string code_barre UK
    enum statut }
  PRET { int id PK
    int exemplaire_id FK
    int adherent_id FK
    enum statut
    date date_echeance
    int prolongations }
  RESERVATION { int id PK
    int livre_id FK
    int adherent_id FK
    enum statut }
  PENALITE { int id PK
    int pret_id FK
    float montant
    bool payee }
  JOURNAL_AUDIT { int id PK
    int utilisateur_id FK
    string action
    string cible
    datetime horodatage }
```

| Relation | Type |
|---|---|
| Catégorie → Livre | 1-N |
| Livre ↔ Auteur | **N-N** (table `livre_auteur`) |
| Livre → Exemplaire | 1-N |
| Exemplaire → Prêt, Utilisateur → Prêt | 1-N |
| Prêt → Pénalité | 1-0..1 |

## 1.5 Rôles et matrice des droits

| Fonction | ADMIN | BIBLIOTHECAIRE | ADHERENT | Anonyme |
|---|:-:|:-:|:-:|:-:|
| Consulter et rechercher dans le catalogue | ✔ | ✔ | ✔ | ✔ |
| Créer, modifier ou supprimer livres, auteurs, catégories, exemplaires | ✔ | ✔ | ✘ 403 | ✘ 401 |
| Demander un prêt, réserver | – | – | ✔ (pour soi) | ✘ |
| Créer un prêt direct, valider, enregistrer un retour | ✔ | ✔ | ✘ 403 | ✘ |
| Prolonger ou annuler un prêt | ✔ | ✔ | ✔ (ses prêts seulement) | ✘ |
| Encaisser une pénalité | ✔ | ✔ | ✘ | ✘ |
| Tableau de bord | ✔ | ✔ | ✘ | ✘ |
| Créer des comptes, changer les rôles | ✔ | ✘ | ✘ | ✘ |
| Journal d'audit | ✔ | ✘ | ✘ | ✘ |

Tests correspondants : `tests/integration/test_admin_et_tableau_de_bord.py::test_trois_roles_droits_differencies`, `tests/security` (S03, S04, S05) et `tests/e2e` (E05).

## 1.6 Workflows à statuts

```mermaid
stateDiagram-v2
  direction LR
  [*] --> DEMANDE : adhérent demande
  [*] --> EN_COURS : prêt direct (personnel)
  DEMANDE --> EN_COURS : validation (RM1-RM3)
  DEMANDE --> ANNULE : annulation
  EN_COURS --> EN_RETARD : échéance dépassée
  EN_COURS --> RENDU : retour
  EN_RETARD --> RENDU : retour + pénalité (RM5)
  RENDU --> [*]
  ANNULE --> [*]
```

```mermaid
stateDiagram-v2
  direction LR
  [*] --> EN_ATTENTE : réservation (RM7)
  EN_ATTENTE --> DISPONIBLE : exemplaire rendu
  EN_ATTENTE --> ANNULEE
  DISPONIBLE --> HONOREE : l'adhérent emprunte
  DISPONIBLE --> EXPIREE
  DISPONIBLE --> ANNULEE
```

Toute autre transition est refusée (règle RM8, code HTTP 409). Les 5 transitions valides et les 20 transitions invalides de l'automate des prêts sont toutes testées (`tests/unit/test_regles.py`).

## 1.7 Interfaces

**API REST** : 42 opérations sur 28 chemins `/api/...`, documentées automatiquement sur `/docs` (Swagger) et `/openapi.json`.

| Groupe | Routes principales |
|---|---|
| Authentification | `POST /api/auth/connexion`, `POST /api/auth/inscription`, `GET /api/auth/moi` |
| Catalogue | `GET/POST /api/livres`, `GET/PATCH/DELETE /api/livres/{id}`, idem pour `/api/categories`, `/api/auteurs` et `/api/exemplaires` |
| Prêts | `GET/POST /api/prets`, `POST /api/prets/{id}/valider \| retour \| prolonger \| annuler`, `POST /api/prets/retards` |
| Réservations, pénalités | `GET/POST /api/reservations`, `POST /api/reservations/{id}/annuler \| expirer`, `GET /api/penalites`, `POST /api/penalites/{id}/payer` |
| Administration | `GET/POST/PATCH/DELETE /api/utilisateurs`, `GET /api/audit`, `GET /api/tableau-de-bord` |
| Intégration | `GET /api/openlibrary/{isbn}` (service tiers Open Library) |
| Supervision | `GET /sante` |

**Interface web** : connexion, catalogue avec recherche, fiche livre, « Mes prêts » (adhérent), gestion des prêts (personnel), tableau de bord, journal d'audit (admin).

## 1.8 Démarche « avant / après »

Le cahier des charges impose de prouver la qualité par des tests réels. Nous avons appliqué une démarche « mesurer, corriger, mesurer à nouveau » à l'ensemble du projet :

1. **Version vulnérable (v1.0)** : application fonctionnelle, avec **16 failles de sécurité (V01-V16)** et **3 défauts de qualité (Q01-Q03)** introduits volontairement et documentés (document 03).
2. **Campagne « avant »** : toutes les couches de test sont exécutées et les rapports sont rangés dans `reports/avant/`.
3. **Corrections** : un commit par famille de failles, chacun associé à son test de confirmation.
4. **Version sécurisée (v2.0)** : la même campagne est relancée et les rapports sont rangés dans `reports/apres/`.
5. **Comparaison** dans les documents 05 (sécurité) et 07 (conformité ISO 25010).

L'historique Git (un commit par famille de failles) montre chaque correction de façon traçable.
