# Conception Technique : Service de Transfert N'tah

## 1. Tables et Contraintes
Trois tables ont été conçues pour garantir l'intégrité comptable et la sécurité :
- **`portefeuilles`** : Stocke le `solde` (entier), le `code_secret_hache` (bcrypt), et l'état `bloque`. 
  - *Contrainte* : `CHECK (solde >= 0)` pour interdire physiquement tout solde négatif au niveau de la base de données.
- **`transferts`** : Enregistre l'opération globale (montant, statut, date).
  - *Contrainte* : `UNIQUE (reference)` pour garantir l'idempotence.
- **`ecritures`** : Implémente la partie double. Chaque transfert génère deux lignes.
  - *Contraintes* : Clés étrangères vers `transferts` et `portefeuilles`. `CHECK (type_operation IN ('DEBIT', 'CREDIT'))`.

## 2. Enchaînement d'un transfert (Requête → Réponse)
1. **Authentification** : Le serveur extrait l'identité de l'émetteur depuis le jeton JWT (jamais du corps de la requête).
2. **Validations métier** : Vérification du montant (≥ 100 FCFA), de l'existence du bénéficiaire, et interdiction des transferts vers soi-même ou vers un compte bloqué.
3. **Vérification du code secret** : Le code fourni est comparé au hachage bcrypt. Après 3 échecs, le portefeuille est bloqué et tracé dans le journal d'audit.
4. **Vérification d'idempotence** : Si la `reference_client` existe déjà dans la table `transferts`, le système renvoie immédiatement la réponse du transfert existant sans rien débiter.
5. **Exécution atomique** : Le système exécute une mise à jour conditionnelle du solde (`UPDATE ... WHERE solde >= montant`), insère les deux écritures comptables (DÉBIT/CREDIT), et valide la transaction (`COMMIT`).

## 3. Prévention du solde négatif et du double débit
- **Solde négatif** : Nous utilisons une **mise à jour atomique** au niveau de PostgreSQL (`UPDATE portefeuilles SET solde = solde - montant WHERE id = X AND solde >= montant`). Si la condition n'est pas remplie, la base de données ne modifie rien (0 ligne affectée), et le code Python lève une erreur "Solde insuffisant". C'est le choix le plus robuste car il résiste aux conditions de course (race conditions), même sous une charge de 20 requêtes simultanées.
- **Double débit** : La contrainte `UNIQUE` sur la colonne `reference` de la table `transferts` agit comme un filet de sécurité ultime. En cas de requête réseau dupliquée, PostgreSQL lève une erreur `IntegrityError`. Le code Python intercepte cette exception, annule la transaction (`ROLLBACK`) et renvoie poliment les données du transfert qui avait déjà réussi.

## 4. Scénario de perte de réponse réseau
Si le débit a eu lieu en base de données mais que la réponse HTTP est perdue (timeout, coupure USSD) :
- **Côté Client** : L'application ou le menu USSD affiche un message d'erreur ou de timeout, et propose souvent de "réessayer".
- **Côté Système** : Le transfert est déjà enregistré avec la référence unique. Lorsque le client renvoie la *même* requête avec la *même* référence, le système détecte l'idempotence (étape 4). Il ne débite pas une seconde fois, mais renvoie une réponse `200 OK` avec les détails du transfert initial. Le client finit par voir le statut "Réussi".

## 5. Ajouts avant une mise en production
- **Rate Limiting** : Ajout d'une limitation stricte du nombre de requêtes par seconde par adresse IP ou par utilisateur pour prévenir les attaques DDoS.
- **Monitoring et Alerting** : Intégration de Prometheus/Grafana pour surveiller le taux d'échec des transferts et les temps de réponse de la base de données.
- **Gestion des secrets** : Déplacement des clés JWT et des chaînes de connexion de base de données vers un coffre-fort sécurisé (ex: HashiCorp Vault ou AWS Secrets Manager).
- **Rotation des journaux** : Mise en place d'une rotation automatique des logs d'audit pour respecter les contraintes de stockage et de confidentialité (RGPD/local).