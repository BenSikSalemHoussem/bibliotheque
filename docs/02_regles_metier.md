# 2. Règles métier

Chaque règle porte un identifiant. Il apparaît dans le code (`app/services/regles.py`, services), dans le champ `regle` des réponses HTTP 409 et dans les noms des tests.

| ID | Règle | Implémentation | Tests |
|---|---|---|---|
| **RM1** | Un adhérent a **au plus 3 prêts actifs** (`DEMANDE`, `EN_COURS`, `EN_RETARD`). | `regles.verifier_droit_emprunt` | unit : `test_rm1_sous_le_quota` (0, 1, 2), `test_rm1_quota_atteint` (3, 4) · intégration : `test_rm1_quota_de_trois_prets` |
| **RM2** | Un adhérent qui a un **prêt en retard** ou une **pénalité impayée** ne peut pas emprunter. | `regles.verifier_droit_emprunt` | unit : `test_rm2_*` · intégration : `test_rm2_retard_bloque_nouvel_emprunt`, `test_rm2_et_rm5_penalite_puis_paiement` |
| **RM3** | Seul un exemplaire **DISPONIBLE**, sans demande en cours, peut être prêté. Un livre avec des prêts actifs ne peut pas être supprimé. | `prets._controler_exemplaire`, `_changer_statut_exemplaire` (v2) | `test_rm3_*`, `test_suppression_refusee_si_pret_actif`, fiabilité `test_f03_double_validation_concurrente` |
| **RM4** | Prêt de **14 jours**. **Une seule prolongation** (+14 j), refusée si le prêt n'est pas `EN_COURS` ou si un autre adhérent a réservé le livre. | `regles.date_echeance`, `regles.verifier_prolongation` | unit : `test_rm4_*` (4 cas de refus) · intégration : `test_rm4_une_seule_prolongation`, `test_rm4_prolongation_refusee_si_reserve` |
| **RM5** | Pénalité de **0,500 DT par jour de retard**, **plafonnée à 10 DT**, créée au retour. | `regles.calculer_penalite` | unit : `test_rm5_penalite` (valeurs limites -5, -1, 0, 1, 2, 19, 20, 21, 365 jours) · intégration : `test_rm2_et_rm5_penalite_puis_paiement` |
| **RM6** | ISBN-13 **valide** (13 chiffres, préfixe 978/979, clé de contrôle) et **unique**. | `regles.isbn13_valide`, `catalogue.creer_livre` | unit : `test_rm6_*` (3 valides, 7 invalides) · intégration : `test_rm6_isbn_invalide_refuse`, `test_rm6_isbn_unique` · API : Newman A10, A11 |
| **RM7** | On ne réserve que si **aucun exemplaire n'est disponible**, avec **une réservation active par livre et par adhérent**. Au retour, la première réservation en attente passe à `DISPONIBLE`. | `reservations.reserver`, `prets.retourner_pret` | `test_rm7_reservation_impossible_si_disponible`, `test_rm7_reservation_unique_et_file_d_attente` |
| **RM8** | Seules les transitions des **automates de statuts** sont permises (prêt : 5 transitions ; réservation : 5 transitions). | `regles.TRANSITIONS_PRET`, `TRANSITIONS_RESERVATION` | unit : 5 transitions valides + 20 invalides (couverture complète de l'automate), réservations · intégration : `test_rm8_*` · API : Newman A16 |
| **RM9** | Le **dernier administrateur actif** ne peut être ni rétrogradé ni désactivé. | `utilisateurs.modifier_utilisateur` | `test_rm9_dernier_admin_protege` |

## Techniques de conception des tests (boîte noire)

- **Partitions d'équivalence.** RM1 : quota non atteint (0-2) et atteint (≥ 3). RM6 : ISBN valide, clé fausse, longueur incorrecte, caractère non numérique, mauvais préfixe.
- **Valeurs limites.** RM5 : autour de 0 jour (-1, 0, 1) et autour du plafond (19, 20, 21 jours). RM1 : 2 et 3 prêts.
- **Test de transitions d'état.** RM8 : chaque transition valide est exercée une fois, chaque paire invalide une fois (couverture « 0-switch » complète).
- **Tables de décision.** RM4 : statut × nombre de prolongations × réservation par un autre adhérent.
