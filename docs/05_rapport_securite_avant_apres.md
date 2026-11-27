# 5. Rapport de sécurité : avant / après

Ce rapport suit la démarche des TP 3 (DAST) et 4 (SAST, SCA) sur l'application BiblioTech :
1. Scan de la version `v1.0-vulnerable`.
2. Analyse de chaque alerte (vrai problème ou faux positif).
3. Correction.
4. Nouveau scan de la version `v2.0-securisee`.

Toutes les valeurs viennent des rapports générés par les outils dans `reports/avant/` et `reports/apres/`.

## 5.1 Synthèse

| Contrôle | Outil | Avant (v1.0) | Après (v2.0) | Critère de sortie | Verdict |
|---|---|---|---|---|---|
| SAST | Bandit 1.9.4 | **8 alertes** : 2 High, 3 Medium, 3 Low | **0 alerte** | 0 High / Medium | ✅ |
| SAST (règles S de Ruff) | Ruff 0.17.6 | 9 alertes de sécurité dans `app/` | 0 | – | ✅ |
| SCA | pip-audit 2.10.1 | **37 entrées**, soit 24 avis distincts, sur 3 paquets | **0 vulnérabilité connue** | 0 CVE | ✅ |
| DAST automatisé | OWASP ZAP (scan complet) | **20 alertes** : 5 High, 5 Medium, 5 Low, 5 Info | **6 alertes, toutes informatives** (0 High, 0 Medium, 0 Low) | 0 High, Medium justifiées | ✅ |
| DAST manuel scripté | `verifications_dast.py` | **0/12 conformes** | **12/12 conformes** | 12/12 | ✅ |
| Tests de confirmation | pytest `tests/security` | **0/20 réussis** (20 échecs = 20 preuves de faille) | **23/23 réussis** | 100 % | ✅ |

## 5.2 SAST : Bandit (test statique du code)

Commande : `bandit -r app`. Rapports : `reports/avant/sast/bandit.{txt,html,json}` et `reports/apres/sast/`.

| # | Règle | Gravité / confiance | CWE | Emplacement (v1.0) | V ou F | Faille | Correction |
|---|---|---|---|---|---|---|---|
| 1 | B324 | High / High | 327 | `app/securite.py:22` | V | V06 MD5 pour les mots de passe | PBKDF2-SHA256 salé |
| 2 | B501 | High / High | 295 | `app/integrations/openlibrary.py:12` | V | V14 `verify=False` | vérification TLS par défaut |
| 3 | B113 | Medium / Low | 400 | `openlibrary.py:12` | V | V14 pas de `timeout` | `timeout=5` |
| 4 | B608 | Medium / Low | 89 | `app/services/catalogue.py:40` | V | V01 injection SQL (comptage) | requête ORM paramétrée |
| 5 | B608 | Medium / Low | 89 | `catalogue.py:41` | V | V01 injection SQL (recherche) | idem |
| 6 | B105 | Low / Medium | 259 | `app/config.py:9` | V | V07 `SECRET_KEY = "secret123"` | variable d'environnement |
| 7 | B105 | Low / Medium | 259 | `config.py:10` | V | V07 `ADMIN_DEFAULT_PASSWORD` | variable d'environnement ou valeur aléatoire |
| 8 | B110 | Low / High | 703 | `openlibrary.py:23` | V | V14 `except: pass` | journalisation et exception métier (503) |

**Les 8 alertes sont de vrais problèmes. Après correction : 0 alerte**, sans aucun `# nosec` (aucune alerte n'a été masquée).

**Limites du SAST constatées.** Bandit n'a vu ni l'IDOR (V04), ni l'absence de contrôle de rôle (V05), ni l'affectation de masse (V15), ni le XSS dans le gabarit Jinja2 (V02), ni l'absence d'en-têtes (V09). Ces failles relèvent de la logique ou de la configuration. Les tests de sécurité (pytest) et le DAST les ont détectées.

## 5.3 SCA : pip-audit (composants tiers)

Commande : `pip-audit -r requirements.txt`. Rapports : `reports/*/sca/pip-audit.{json,txt}`.

| Paquet (v1.0) | Avis distincts | Exemples de CVE | Version corrigée (v2.0) |
|---|---|---|---|
| PyJWT 1.7.1 | 12 | CVE-2022-29217 (confusion d'algorithme), CVE-2026-32597, CVE-2025-45768… | 2.15.1 |
| urllib3 1.26.20 | 7 | CVE-2025-50181 (redirections), CVE-2025-66418, CVE-2025-66471 (décompression)… | 2.8.0 |
| Jinja2 3.1.2 | 5 | CVE-2024-22195, CVE-2024-34064 (XSS par `xmlattr`), CVE-2024-56326, CVE-2025-27516 (sortie du bac à sable) | 3.1.6 |

Après la mise à jour (commit `129b465`) : **« No known vulnerabilities found »**. Les 33 dépendances résolues ont été vérifiées.

*Remarque de mise en œuvre.* Locust exige urllib3 ≥ 2, ce qui est incompatible avec la version vulnérable figée en v1.0. Pour la campagne « avant », le générateur de charge a été lancé depuis un environnement séparé (variable `LOCUST`). L'application testée tournait bien avec ses propres dépendances v1.0.

## 5.4 DAST manuel scripté (cahier de test, sur le modèle D01-D07 du TP 3)

Script `scripts/verifications_dast.py`. De vraies requêtes HTTP sont envoyées à l'application en marche (10 000 livres). D11 et D12 ont été ajoutés après l'analyse du scan ZAP de la v1.0.

| ID | Test | Attendu (sûr) | Observé AVANT (v1.0) | Observé APRÈS (v2.0) |
|---|---|---|---|---|
| D01 | En-têtes de sécurité CSP, X-Frame-Options, X-Content-Type-Options | Les 3 en-têtes présents | ❌ manquants : content-security-policy, x-frame-options, x-content-type-options | ✅ les 3 en-têtes présents |
| D02 | Ligne Server de la réponse | Pas de nom/version du serveur | ❌ Server: uvicorn | ✅ en-tête Server absent |
| D03 | /catalogue?q=<script>alert(1)</script> | Texte affiché tel quel, non exécuté | ❌ script renvoyé tel quel (exécutable) | ✅ texte échappé (&lt;script&gt;) |
| D04 | Recherche : ') UNION SELECT ... FROM utilisateurs -- | Aucune donnée de compte | ❌ comptes exposés, ex. admin@bibliotech.tn / hash 0192023a7bbd73250516f069df18b500 | ✅ HTTP 200, aucune donnée de compte |
| D05 | Recherche : x') OR 1=1 -- | 0 résultat (pas tout le catalogue) | ❌ HTTP 200, total = 10000 | ✅ HTTP 200, total = 0 |
| D06 | Recherche avec une apostrophe ' seule | Aucune trace technique | ❌ HTTP 500, trace Python/SQL affichée | ✅ HTTP 200, aucune trace |
| D07 | Cookie de session après connexion web | HttpOnly et SameSite | ❌ options du cookie : Path=/, SameSite=lax | ✅ options du cookie : HttpOnly, Max-Age=3600, Path=/, SameSite=lax |
| D08 | 5 mots de passe faux puis le bon | Compte bloqué temporairement | ❌ 6e tentative (bon mot de passe) : HTTP 200 | ✅ 6e tentative (bon mot de passe) : HTTP 429 |
| D09 | Jeton JWT forgé avec un secret faible | HTTP 401 | ❌ jeton forgé (secret « secret123 ») : HTTP 200 | ✅ jeton forgé (secret « secret123 ») : HTTP 401 |
| D10 | Inscription publique avec "role": "ADMIN" | Rôle ADHERENT imposé | ❌ HTTP 201, rôle obtenu : ADMIN | ✅ HTTP 201, rôle obtenu : ADHERENT |
| D11 | Formulaire de connexion soumis sans jeton anti-CSRF (alerte ZAP) | Requête refusée | ❌ formulaire POST sans jeton anti-CSRF : HTTP 303 (connexion acceptée) | ✅ formulaire POST sans jeton anti-CSRF : HTTP 403 |
| D12 | Numéro de page démesuré (alerte ZAP Integer Overflow) | Erreur 4xx, jamais 500 | ❌ page=666…6 (40 chiffres) : HTTP 500 | ✅ page=666…6 (40 chiffres) : HTTP 422 |

**Avant : 0/12 conformes. Après : 12/12 conformes.** Détail : `reports/*/dast/verifications_dast.md`.

## 5.5 DAST automatisé : OWASP ZAP (fiche d'analyse des alertes, annexe A du TP 3)

Commande : `zap-full-scan.py` (spider, puis scan passif et actif), dans le conteneur `ghcr.io/zaproxy/zaproxy:stable`, sur une base de 40 livres (le spider parcourt toutes les pages).

### Avant (v1.0) : 20 alertes

| N° | Alerte ZAP | Adresse / paramètre | Risque (confiance) | V / F | Analyse et correction |
|---|---|---|---|---|---|
| 1 | SQL Injection | `/catalogue?q='` | High (Low) | **V** | V01. Erreur 500 provoquée par l'apostrophe. Confirmée par D04/D05 (fuite des comptes par UNION). Corrigée par une requête paramétrée |
| 2 | Cross Site Scripting (Reflected) | `/catalogue?q=</p><scrIpt>…` | High (Medium) | **V** | V02. Corrigée par l'échappement Jinja2 |
| 3 | Cross Site Scripting (DOM Based) | `/?name=abc#<img onerror=…>` | High (High) | **F** | L'application ne contient **aucun JavaScript** (CSP `script-src 'self'`, aucun fichier .js servi). La charge utile placée dans le fragment `#…` n'est jamais lue par un script. Alerte probablement provoquée par l'exécution du XSS réfléchi n°2 lors de la navigation du spider. Elle disparaît en v2.0 sans correction spécifique |
| 4 | Path Traversal | `/catalogue?categorie_id=catalogue` | High (Low) | **F** | Aucun fichier n'est lu à partir d'un paramètre. ZAP compare des réponses : une valeur non numérique était ignorée en silence, donc la page retournée ressemblait à « un fichier inclus ». Durcissement DR6 : filtre invalide refusé (400) |
| 5 | Source Code Disclosure - File Inclusion | idem | High (Medium) | **F** | Même cause que le n°4 (comparaison de similarité de réponses). DR6 |
| 6 | Absence of Anti-CSRF Tokens | formulaire `/connexion` | Medium (Low) | **V** | **Faille non prévue (V17).** Le formulaire de connexion et tous les POST web n'avaient pas de jeton anti-CSRF. Correction : jeton de double soumission |
| 7 | Anti-CSRF Tokens Check | `POST /connexion` | Medium (Medium) | **V** | Idem n°6 |
| 8 | Content Security Policy (CSP) Header Not Set | toutes les pages | Medium (High) | **V** | V09. Correction : en-tête CSP strict |
| 9 | Missing Anti-clickjacking Header | toutes les pages | Medium (Medium) | **V** | V09. Correction : `X-Frame-Options: DENY` et `frame-ancestors 'none'` |
| 10 | Integer Overflow Error | `/catalogue?page=634100751…` | Medium (Medium) | **V** | **Défaut non prévu (DR5).** Erreur 500 (entier trop grand pour SQLite). Correction : `page ≤ 10 000`, réponse 422 |
| 11 | X-Content-Type-Options Header Missing | toutes les pages | Low (Medium) | **V** | V09. Correction : `nosniff` |
| 12 | Permissions Policy Header Not Set | idem | Low (Medium) | **V** | En-tête `Permissions-Policy` ajouté |
| 13-15 | Cross-Origin-Embedder / Opener / Resource-Policy Header Missing | idem | Low (Medium) | **V** | En-têtes COEP, COOP et CORP ajoutés |
| 16 | Storable and Cacheable Content | `/catalogue`, `/livres/12` | Info | V | `Cache-Control: no-store` sur les pages dynamiques |
| 17 | User Controllable HTML Element Attribute | `categorie_id` | Info | F | La valeur sert seulement à choisir l'option `selected`. Elle est échappée par Jinja2 |
| 18-20 | Authentication Request Identified, Non-Storable Content, User Agent Fuzzer | – | Info | – | Informations sans risque |

### Après (v2.0)

Trois passes ont été nécessaires. Les rapports des deux passes intermédiaires sont conservés comme preuve de l'analyse.

| Passe | Rapport | Alertes | Analyse |
|---|---|---|---|
| 1 | `reports/apres/dast/passe1_faux_positifs/` | 8 : 2 High (Path Traversal, Source Code Disclosure - File Inclusion), 6 Info | Les 2 alertes High portent sur `categorie_id=catalogue`. **Faux positifs** : aucun fichier n'est lu. Un filtre invalide était ignoré en silence, et ZAP en déduisait une inclusion. Correction de durcissement DR6 |
| 2 | `reports/apres/dast/passe2_faux_positif/` | 7 : 1 High (File Inclusion), 6 Info | Toujours un faux positif. Une valeur longue recevait 422 (contrôle `max_length`) et une courte 400 : ZAP compare ces deux réponses. Validation unifiée (même réponse 400) |
| **Finale** | `reports/apres/dast/zap.{html,json,md}` | **6, toutes « Informational » : 0 High, 0 Medium, 0 Low** | Voir ci-dessous |

| Alerte finale (Informational) | Analyse |
|---|---|
| Authentication Request Identified | Information : ZAP a reconnu le formulaire de connexion |
| Session Management Response Identified | Information : le cookie de session a été repéré |
| Cookie Slack Detector | Information : certaines pages répondent de la même façon avec ou sans cookie (pages publiques du catalogue). Comportement normal |
| Non-Storable Content | Effet voulu de `Cache-Control: no-store` |
| User Agent Fuzzer | Information : réponses identiques quel que soit le navigateur annoncé |
| User Controllable HTML Element Attribute (Potential XSS) | **F** : la valeur sert seulement à cocher l'option `selected` de la liste. Elle est validée (chiffres uniquement) et échappée par Jinja2. Le test S02 et le contrôle D03 confirment l'absence de XSS |

**Bilan ZAP : 20 alertes, dont 5 High → 6 alertes informatives.** Les 2 alertes High réelles (injection SQL, XSS) sont corrigées. Les 3 alertes High faux positifs ont été analysées et ont disparu après durcissement.

## 5.6 Tests de confirmation et de régression (ISTQB)

- **Confirmation.** Chaque faille a son test, dans `tests/security/test_securite.py` (correspondance dans le document 03). Avant : 20 tests, tous en échec. Après : 23 tests, tous réussis. Le décompte inclut les tests S15 (CSRF), ajoutés après la découverte de V17 par ZAP.
- **Régression.** Après les corrections, les 140 tests unitaires et d'intégration, les 22 (+ 8 ignorés volontairement : audit axe une seule fois, sous Chromium) tests E2E sur 3 navigateurs et les 38 assertions Newman sont rejoués. Tous réussissent : les corrections n'ont rien cassé.

## 5.7 SAST vs DAST : ce que chaque approche a trouvé

| Faille | Bandit (SAST) | pip-audit (SCA) | ZAP (DAST) | D01-D12 | pytest sécurité |
|---|:-:|:-:|:-:|:-:|:-:|
| V01 Injection SQL | ✔ | | ✔ | ✔ | ✔ |
| V02 XSS réfléchi | | | ✔ | ✔ | ✔ |
| V04 IDOR, V05 rôle manquant | | | | | ✔ |
| V06 MD5, V07 secrets | ✔ | | | ✔ (D09) | ✔ |
| V08 force brute, V13 journalisation | | | | ✔ (D08) | ✔ |
| V09 en-têtes de sécurité | | | ✔ | ✔ (D01, D02) | ✔ |
| V10 cookie sans HttpOnly | | | (non vu : scan non authentifié) | ✔ (D07) | ✔ |
| V11 traces techniques | | | ✔ (via l'erreur 500) | ✔ | ✔ |
| V12 dépendances | | ✔ | | | |
| V14 appel externe non sécurisé | ✔ | | | | ✔ |
| V15 affectation de masse, V16 mots de passe faibles | | | | ✔ (D10) | ✔ |
| V17 CSRF, DR5 dépassement d'entier | | | ✔ | ✔ (D11, D12) | ✔ |

**Conclusion.** Aucun outil ne trouve tout. Le SAST montre la ligne fautive tôt dans le projet. Le SCA est le seul à voir les CVE des dépendances. Le DAST confirme l'exploitabilité et a trouvé deux problèmes que nous n'avions pas prévus. Les tests de sécurité automatisés couvrent les failles de logique (droits, propriétaires, rôles) qu'aucun scanner non authentifié ne voit. C'est cette combinaison qui justifie une stratégie multi-couches.

## 5.8 Risques résiduels acceptés

| Élément | Justification |
|---|---|
| CSP assouplie sur `/docs` (`'unsafe-inline'` et CDN jsdelivr) | La page Swagger générée par FastAPI en a besoin. Elle ne reçoit aucune donnée utilisateur. On peut désactiver `/docs` en production |
| Cookie sans `Secure` en local | L'application est servie en HTTP sur 127.0.0.1. `COOKIE_SECURE=1` est à activer derrière HTTPS |
| Connexion plus lente (PBKDF2, 600 000 itérations) | Choix volontaire, recommandé par l'OWASP. Mesuré au document 07 (§ performance). La connexion n'a lieu qu'une fois par session |
