# Conception Technique : Transferts N'tah (Exercice 4)

## 1. Modélisation des données
Trois tables ont été ajoutées pour respecter les principes comptables et fonctionnels :
- **`portefeuilles`** : Contient le solde, le code secret haché (bcrypt), le compteur d'échecs et l'état de blocage. Une contrainte `CHECK (solde >= 0)` garantit l'intégrité au niveau de la base de données.
- **`transferts`** : Enregistre l'opération globale. La colonne `reference` possède une contrainte `UNIQUE` pour garantir l'idempotence.
- **`ecritures`** : Implémente la partie double. Chaque transfert génère systématiquement deux lignes : un `DEBIT` pour l'émetteur et un `CREDIT` pour le bénéficiaire, avec le même montant.

## 2. Garantie d'idempotence
Pour éviter qu'une requête réseau perdue et renvoyée ne double le débit :
- Le client envoie une `reference_client` unique.
- Avant tout traitement, le système vérifie si cette référence existe déjà. Si oui, il renvoie immédiatement le transfert existant (réponse `200 OK`), sans exécuter de nouvelle écriture.
- En cas de condition de course extrême (race condition) où deux requêtes identiques passeraient la vérification initiale simultanément, la contrainte `UNIQUE` de PostgreSQL lèvera une erreur `IntegrityError`. Cette exception est interceptée (`try...except`), un `rollback` est effectué, et le système renvoie tout de même le transfert déjà enregistré, garantissant ainsi qu'un seul débit a eu lieu.

## 3. Prévention des soldes négatifs et Conditions de course
Pour gérer les pics de charge (ex: 20 demandes simultanées sur un solde de 10 000 FCFA) :
- **Verrouillage pessimiste (`SELECT ... FOR UPDATE`)** : Avant de modifier le solde, la ligne du portefeuille émetteur est verrouillée au niveau de la base de données. Les autres requêtes concurrentes sont mises en attente jusqu'à la fin de la transaction (`COMMIT`).
- **Contrainte de base de données** : En plus du verrou, la contrainte `CHECK (solde >= 0)` sur la table `portefeuilles` agit comme un filet de sécurité absolu. Même en cas de bug logique, PostgreSQL rejettera toute tentative de passage en solde négatif.

## 4. Sécurité du code secret
- Le code à 4 chiffres n'est jamais stocké en clair. Il est haché avec `bcrypt` (via la fonction `hacher_mot_de_passe` ajoutée à `app.securite`).
- Après 3 échecs consécutifs, le champ `bloque` du portefeuille passe à `True`, interdisant toute nouvelle opération jusqu'à une intervention administrative.