# Réponses aux questions sur le premier test

## 1. Échéance et commits du 26 novembre
Le premier test a été envoyé le 23 novembre 2026 à 12h56, avec un délai de 72h (échéance le 26 novembre à 12h56). Mes commits du 26 novembre entre 1h35 et 5h25 (restitution à 05h38) sont donc arrivés **avant** l'échéance, avec une marge d'environ 7 heures.

## 2. Comptage de la tentative avant vérification (`app/tentatives.py`, fonction `compter_tentative`)
On enregistre la tentative immédiatement pour uniformiser le temps de réponse du serveur, que l'identifiant existe ou non. Sinon, un attaquant pourrait utiliser une attaque par canal auxiliaire (timing attack) : les réponses pour les identifiants inconnus seraient plus rapides (pas de calcul bcrypt), permettant de deviner quels comptes existent en mesurant le temps de réponse.

## 3. Blocage par un tiers et apport de l'exercice 2 (`app/tentatives.py` et `app/auth.py`)
Oui, le blocage par identifiant seul permet à un tiers de bloquer le compte d'un vrai marchand en devinant son identifiant. L'exercice 2 ajoute un blocage par **adresse IP** (après 20 échecs). Cela protège le compte cible : l'attaquant sera bloqué au niveau de son IP avant de pouvoir atteindre la limite de 5 échecs sur le compte du marchand.

## 4. Idempotence des imports (`app/imports.py`, fonction `importer_csv`)
Le système vérifie si la `reference` du fichier CSV existe déjà dans la table `paiements`. Si elle existe avec exactement les mêmes données, la ligne est ignorée ("déjà présente"). Si elle existe mais avec des données différentes (ex: montant différent), la ligne est explicitement **rejetée** avec le motif "référence déjà présente avec des données différentes" pour éviter toute corruption silencieuse.

## 5. Isolation des marchands (`app/releves.py`, fonction `releve_marchand`)
La clause `WHERE` de la requête SQLAlchemy filtre systématiquement les résultats en imposant : `Paiement.code_marchand == utilisateur.code_marchand`. Cela garantit qu'un marchand ne peut interroger que ses propres paiements.

## 6. Fonction `masquer_telephone` (`app/masquage.py`, fonction `masquer_telephone`)
La fonction renvoie `'+XX XX X0 01'` pour l'entrée `'+237699000001'`. Ce format conserve les deux derniers chiffres et masque le reste avec des `X`, ce qui est suffisant pour la confidentialité sans casser l'affichage.

## 7. Répartition du travail et proposition d'IA refusée
J'ai utilisé Qwen pour générer la structure initiale des fichiers de tests et pour m'aider sur les verrous de base de données. La logique métier (calcul des frais, vérification des colonnes CSV, gestion du verrou d'import) a été écrite et relue par moi-même.

**Proposition d'IA refusée** : Lors du premier test (import CSV), Qwen m'avait proposé de gérer les imports simultanés du même fichier avec une simple vérification Python du type `if reference_deja_presente: skip`. J'ai refusé cette proposition et imposé l'utilisation du verrou PostgreSQL `pg_advisory_xact_lock` dans `app/imports.py`. La raison est qu'une vérification Python seule est sujette à une **condition de course** : si deux imports démarrent en même temps, les deux threads peuvent lire "la référence n'existe pas" avant que l'un d'eux n'ait le temps d'insérer, ce qui provoquerait des doublons ou une erreur 500 (`UniqueViolation`). Le verrou transactionnel PostgreSQL garantit que les imports s'exécutent strictement l'un après l'autre au niveau de la base de données, ce qui est la seule solution fiable pour un système de paiement.

## 8. Expérience passée (Portefeuille électronique / USSD / Grand livre)
Je n'ai pas d'expérience professionnelle directe sur les portefeuilles électroniques ou les menus USSD. Ce projet a été l'occasion de concevoir cette architecture de zéro en appliquant les principes comptables de partie double (chaque transfert génère un débit et un crédit de somme nulle) et les mécanismes de verrous de base de données (`SELECT ... FOR UPDATE` et mises à jour atomiques) pour garantir l'intégrité des soldes sous forte charge. J'ai également implémenté l'idempotence via des contraintes `UNIQUE` en base pour gérer les cas de perte de réponse réseau, un scénario critique dans les systèmes de paiement mobile.