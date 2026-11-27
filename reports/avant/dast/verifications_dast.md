| ID | Test | Résultat attendu (sûr) | Observé | Verdict |
|---|---|---|---|---|
| D01 | En-têtes de sécurité CSP, X-Frame-Options, X-Content-Type-Options | Les 3 en-têtes présents | manquants : content-security-policy, x-frame-options, x-content-type-options | NON conforme |
| D02 | Ligne Server de la réponse | Pas de nom/version du serveur | Server: uvicorn | NON conforme |
| D03 | /catalogue?q=<script>alert(1)</script> | Texte affiché tel quel, non exécuté | script renvoyé tel quel (exécutable) | NON conforme |
| D04 | Recherche : ') UNION SELECT ... FROM utilisateurs -- | Aucune donnée de compte | comptes exposés, ex. admin@bibliotech.tn / hash 0192023a7bbd73250516f069df18b500 | NON conforme |
| D05 | Recherche : x') OR 1=1 -- | 0 résultat (pas tout le catalogue) | HTTP 200, total = 10000 | NON conforme |
| D06 | Recherche avec une apostrophe ' seule | Aucune trace technique | HTTP 500, trace Python/SQL affichée | NON conforme |
| D07 | Cookie de session après connexion web | HttpOnly et SameSite | options du cookie : Path=/, SameSite=lax | NON conforme |
| D08 | 5 mots de passe faux puis le bon | Compte bloqué temporairement | 6e tentative (bon mot de passe) : HTTP 200 | NON conforme |
| D09 | Jeton JWT forgé avec un secret faible | HTTP 401 | jeton forgé (secret « secret123 ») : HTTP 200 | NON conforme |
| D10 | Inscription publique avec "role": "ADMIN" | Rôle ADHERENT imposé | HTTP 201, rôle obtenu : ADMIN | NON conforme |
| D11 | Formulaire de connexion soumis sans jeton anti-CSRF (alerte ZAP) | Requête refusée | formulaire POST sans jeton anti-CSRF : HTTP 303 (connexion acceptée) | NON conforme |
| D12 | Numéro de page démesuré (alerte ZAP Integer Overflow) | Erreur 4xx, jamais 500 | page=666…6 (40 chiffres) : HTTP 500 | NON conforme |

**0/12 vérifications conformes** (2026-11-24 15:56, cible http://127.0.0.1:8000).
