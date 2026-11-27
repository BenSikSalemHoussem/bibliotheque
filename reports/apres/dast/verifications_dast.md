| ID | Test | Résultat attendu (sûr) | Observé | Verdict |
|---|---|---|---|---|
| D01 | En-têtes de sécurité CSP, X-Frame-Options, X-Content-Type-Options | Les 3 en-têtes présents | les 3 en-têtes présents | Conforme |
| D02 | Ligne Server de la réponse | Pas de nom/version du serveur | en-tête Server absent | Conforme |
| D03 | /catalogue?q=<script>alert(1)</script> | Texte affiché tel quel, non exécuté | texte échappé (&lt;script&gt;) | Conforme |
| D04 | Recherche : ') UNION SELECT ... FROM utilisateurs -- | Aucune donnée de compte | HTTP 200, aucune donnée de compte | Conforme |
| D05 | Recherche : x') OR 1=1 -- | 0 résultat (pas tout le catalogue) | HTTP 200, total = 0 | Conforme |
| D06 | Recherche avec une apostrophe ' seule | Aucune trace technique | HTTP 200, aucune trace | Conforme |
| D07 | Cookie de session après connexion web | HttpOnly et SameSite | options du cookie : HttpOnly, Max-Age=3600, Path=/, SameSite=lax | Conforme |
| D08 | 5 mots de passe faux puis le bon | Compte bloqué temporairement | 6e tentative (bon mot de passe) : HTTP 429 | Conforme |
| D09 | Jeton JWT forgé avec un secret faible | HTTP 401 | jeton forgé (secret « secret123 ») : HTTP 401 | Conforme |
| D10 | Inscription publique avec "role": "ADMIN" | Rôle ADHERENT imposé | HTTP 201, rôle obtenu : ADHERENT | Conforme |
| D11 | Formulaire de connexion soumis sans jeton anti-CSRF (alerte ZAP) | Requête refusée | formulaire POST sans jeton anti-CSRF : HTTP 403 | Conforme |
| D12 | Numéro de page démesuré (alerte ZAP Integer Overflow) | Erreur 4xx, jamais 500 | page=666…6 (40 chiffres) : HTTP 422 | Conforme |

**12/12 vérifications conformes** (2026-11-24 16:21, cible http://127.0.0.1:8000).
