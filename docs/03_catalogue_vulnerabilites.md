# 3. Catalogue des failles et défauts volontaires

> **Attention.** La version `v1.0-vulnerable` contient des failles **introduites volontairement**, comme les mini-boutiques des TP 3 et 4. Elle ne doit jamais être exposée sur un réseau. Elle ne s'exécute que sur `127.0.0.1` (règle d'or du TP 3 : on n'attaque que sa propre application).

Pour voir le code d'une faille : `git show v1.0-vulnerable:<fichier>`. Pour voir sa correction : `git show <commit>`.

## 3.1 Failles de sécurité (V01-V16)

| ID | Faille | OWASP Top 10 2021 | CWE | Emplacement en v1.0 | Exploitation (v1.0) | Détectée par | Correction (commit) | Test de confirmation |
|---|---|---|---|---|---|---|---|---|
| V01 | Injection SQL dans la recherche du catalogue | A03 Injection | CWE-89 | `app/services/catalogue.py:34-46` (SQL construit avec une f-string) | `q=zzz') UNION SELECT id, email, mot_de_passe_hash, 0 FROM utilisateurs --` affiche les e-mails et les empreintes de tous les comptes | Bandit B608, Ruff S608, ZAP « SQL Injection », D04/D05, S01 | `183ab98` : requête ORM paramétrée, échappement de `%` et `_` | S01, S01b, D04, D05 |
| V02 | XSS réfléchi sur la page catalogue | A03 Injection | CWE-79 | `app/templates/catalogue.html:19` (filtre `\|safe`) | `/catalogue?q=<script>alert(1)</script>` exécute le script | ZAP « Cross Site Scripting (Reflected) », D03, S02 | `40dfea0` : échappement automatique Jinja2 | S02, D03 |
| V03 | *(identifiant réservé : XSS stocké, écarté car redondant avec V02)* | | | | | | | |
| V04 | IDOR : lecture du prêt d'un autre adhérent | A01 Contrôle d'accès | CWE-639 | `app/services/prets.py:38` | `GET /api/prets/{id}` avec le jeton d'un autre adhérent renvoie 200 | Test S03 (non visible par un scanner non authentifié) | `09b0cd9` : contrôle du propriétaire, réponse 404 | S03 |
| V05 | Suppression d'un livre sans contrôle de rôle | A01 Contrôle d'accès | CWE-285 | `app/api/catalogue.py:71` | Un adhérent supprime un livre (`DELETE /api/livres/1` renvoie 204) | Test S04 | `09b0cd9` : dépendance `personnel` | S04 |
| V06 | Mots de passe hachés en MD5 sans sel | A02 Défaillances cryptographiques | CWE-327, CWE-916, CWE-759 | `app/securite.py:21` | Les empreintes volées via V01 se cassent instantanément (`0192023a7bbd73250516f069df18b500` = MD5 de « admin123 ») | Bandit B324, S06 | `ce2eeac` : PBKDF2-SHA256, sel aléatoire, 600 000 itérations | S06 |
| V07 | Secrets écrits dans le code, jeton valable 30 jours | A02 / A07 | CWE-798, CWE-613 | `app/config.py:8-12` (`SECRET_KEY = "secret123"`, `ADMIN_DEFAULT_PASSWORD = "admin123"`) | Un jeton ADMIN forgé avec « secret123 » est accepté. Connexion admin avec admin123 | Bandit B105, D09, S07, S07b, S07c | `ce2eeac` : variables d'environnement, durée 60 min | S07, S07b, S07c, D09 |
| V08 | Pas de protection contre la force brute | A07 Identification et authentification | CWE-307 | `app/services/utilisateurs.py:21` | Nombre illimité d'essais de mot de passe | D08, S08 | `ce2eeac` : blocage 15 min après 5 échecs (HTTP 429) | S08, D08 |
| V09 | En-têtes de sécurité absents, serveur identifié | A05 Mauvaise configuration | CWE-693, CWE-200 | `app/main.py` (aucun en-tête), `app/__main__.py` (`server: uvicorn`) | Clickjacking possible, aucune défense CSP contre le XSS | ZAP « CSP Header Not Set », « Missing Anti-clickjacking Header », « X-Content-Type-Options Header Missing », « Server Leaks… », D01/D02, S10 | `c7f2c73` : middleware d'en-têtes, `server_header=False` | S10, D01, D02 |
| V10 | Cookie de session sans HttpOnly, sans Secure ni durée limitée | A05 / A07 | CWE-1004 | `app/web/routes.py:108` | Un XSS (V02) peut lire le cookie de session avec `document.cookie`. Le jeton reste valable 30 jours. *(Starlette pose `SameSite=Lax` par défaut : D07 l'a constaté)* | D07, S11 | `c7f2c73` : HttpOnly, Max-Age, Secure activable | S11, D07 |
| V11 | Mode debug : traces techniques renvoyées au client | A05 Mauvaise configuration | CWE-209, CWE-489 | `app/config.py:15`, `app/main.py:31` | `q='` renvoie une trace Python complète avec la requête SQL et les chemins du serveur | ZAP « Application Error Disclosure », D06, S12 | `c7f2c73` : `DEBUG=False`, gestionnaire d'erreur générique | S12, S12b, D06 |
| V12 | Dépendances avec des vulnérabilités connues | A06 Composants vulnérables | CWE-1104 | `requirements.txt` : Jinja2 3.1.2, PyJWT 1.7.1, urllib3 1.26.20 | CVE publiées (voir `reports/avant/sca/`) | **pip-audit** (SCA) | `129b465` : Jinja2 3.1.6, PyJWT 2.15.1, urllib3 2.8.0 | pip-audit : 0 vulnérabilité |
| V13 | Échecs de connexion non journalisés | A09 Journalisation et surveillance | CWE-778 | `app/services/utilisateurs.py:22` | Une attaque par force brute ne laisse aucune trace | S13 | `ce2eeac` : `CONNEXION_ECHEC`, `COMPTE_BLOQUE` | S13 |
| V14 | Appel au service tiers sans vérification TLS ni délai maximum, erreur avalée | A05 / A08 | CWE-295, CWE-400, CWE-390 | `app/integrations/openlibrary.py:11-25` (`verify=False`, pas de `timeout`, `except: pass`) | Interception possible (attaque de l'homme du milieu). Blocage indéfini si le service ne répond pas. Une panne donne un 404 trompeur | Bandit B501, B113, B110, S14, F04 | `aaf546b` | S14, F04 |
| V15 | Affectation de masse : choix du rôle à l'inscription | A04 Conception non sécurisée / A01 | CWE-915 | `app/schemas.py:37`, `app/services/utilisateurs.py:43` | `POST /api/auth/inscription {"role": "ADMIN"}` crée un administrateur | D10, S05 | `09b0cd9` | S05, D10 |
| V16 | Pas de politique de mot de passe | A07 | CWE-521 | `app/schemas.py` (`min_length=1`) | Inscription acceptée avec le mot de passe « 1 » | S09 | `09b0cd9` : 10 caractères, minuscule, majuscule, chiffre | S09 |

**Chaîne d'attaque démontrée sur la v1.0.**
1. V01 (injection SQL) fait fuir les empreintes.
2. V06 (MD5 sans sel) permet de retrouver les mots de passe.
3. V07 (secret JWT connu) permet de forger un jeton administrateur.
4. V13 (absence de journalisation) fait que rien n'est tracé.

## 3.2 Défauts de qualité non liés à la sécurité (Q01-Q03)

| ID | Défaut | Caractéristique ISO 25010 | Emplacement en v1.0 | Symptôme | Détecté par | Correction | Preuve |
|---|---|---|---|---|---|---|---|
| Q01 | Requêtes N+1 dans la recherche (4 requêtes SQL de plus par livre affiché), pas d'index | Efficacité de performance (comportement temporel) | `app/services/catalogue.py:50` | **94 requêtes SQL** pour afficher une page de 20 livres (v2.0 : **4**), mesuré par `python -m scripts.compter_requetes` | Locust (p95 avant/après) | `183ab98` : chargement groupé, agrégat unique, index | `reports/*/perf/` |
| Q02 | Validation et retour de prêt non atomiques (commit intermédiaire), condition de course | Fiabilité (tolérance aux pannes, intégrité) | `app/services/prets.py:146-169` | Une panne entre deux commits laisse un prêt `EN_COURS` sur un exemplaire `DISPONIBLE`. Deux validations simultanées prêtent le même exemplaire | Tests F01, F02, F03 | `24897f3` : transaction unique et `UPDATE … WHERE statut = attendu` | `reports/*/fiabilite/` |
| Q03 | Panne du service tiers non gérée | Fiabilité (tolérance aux pannes) | `app/integrations/openlibrary.py` | Erreur masquée en 404 « Livre inconnu » | Test F04 | `aaf546b` | `reports/*/fiabilite/` |

## 3.3 Défauts réels trouvés pendant les tests (non volontaires)

Ces défauts n'avaient pas été planifiés. Les tests les ont trouvés, ce qui montre l'intérêt de chaque couche :

| Défaut | Trouvé par | Description | Correction |
|---|---|---|---|
| DR1 | E2E Playwright (E02, E04) | Un formulaire envoyé avec « Toutes catégories » (`categorie_id=` vide) donnait une erreur 422 brute au lieu des résultats | Conversion tolérante des champs vides (`entier_ou_none`, `date_ou_none` dans `app/web/routes.py`), corrigé avant le tag v1.0 |
| DR2 | E2E Playwright (E06, mobile 390 px) | Défilement horizontal de toute la page sur smartphone (largeur 591 px) | Tableaux défilants sous 640 px (`style.css`), corrigé avant le tag v1.0 |
| DR3 | Tests d'intégration (exécutions répétées) | Des assertions lisaient le cache de la session SQLAlchemy et non la base : le test réussissait ou échouait selon le ramasse-miettes | `db.expire_all()` avant les vérifications |

## 3.4 Défauts trouvés par les outils sur la v1.0 et la v2.0 (non prévus)

| ID | Trouvé par | Description | Correction | Test |
|---|---|---|---|---|
| V17 | ZAP « Absence of Anti-CSRF Tokens » (v1.0) | Aucun formulaire POST n'était protégé contre la falsification de requête inter-sites (CWE-352, A01) | Jeton de double soumission : cookie HttpOnly SameSite=Strict + champ caché (`6f7d463`) | S15, S15b, S15c, D11 |
| DR4 | Newman A19 (v1.0) | Supprimer un livre qui a un historique de prêts provoquait une erreur 500 (intégrité référentielle) | Refus 409 `INTEGRITE`, historique conservé (`6f7d463`) | `test_suppression_refusee_si_historique_de_prets`, Newman A19-A23 |
| DR5 | ZAP « Integer Overflow Error » (v1.0) | `page=634100751…` provoquait une erreur 500 (entier trop grand pour SQLite) | `page ≤ 10 000` (422) (`6f7d463`) | F09, D12 |
| DR6 | ZAP « Path Traversal », « Source Code Disclosure - File Inclusion » (v2.0, passes 1 et 2) | Faux positifs (aucun fichier n'est lu), causés par une validation incohérente de `categorie_id` : valeur ignorée en silence, puis 400 ou 422 selon la longueur | Validation unique : toute valeur non numérique ou trop longue renvoie la même réponse 400 (2 commits « fix(DR6) ») | `test_filtre_invalide_refuse` |

L'analyse détaillée des alertes ZAP se trouve dans le document 05.
