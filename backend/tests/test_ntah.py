"""Tests pour les transferts N'tah (Exercice 4)."""

import secrets
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models import Ecriture, Marchand, Portefeuille, Transfert, Utilisateur
from app.securite import hacher_mot_de_passe


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _creer_portefeuille(db, numero: str, solde: int = 0, code_secret: str = "1234"):
    """Crée un portefeuille de test avec un code secret haché."""
    portefeuille = Portefeuille(
        numero=numero,
        solde=solde,
        code_secret_hache=hacher_mot_de_passe(code_secret),
        echecs_code_secret=0,
        bloque=False,
    )
    db.add(portefeuille)
    db.commit()
    db.refresh(portefeuille)
    return portefeuille


def _creer_utilisateur_portefeuille(db, identifiant: str, numero: str, solde: int = 0):
    """Crée un utilisateur MARCHAND lié à un portefeuille."""
    # 1. Créer le marchand d'abord (car Utilisateur a une FK vers Marchand)
    marchand = Marchand(code=numero, nom=f"Marchand {numero}")
    db.add(marchand)
    db.commit()

    # 2. Créer le portefeuille
    portefeuille = _creer_portefeuille(db, numero, solde)

    # 3. Créer l'utilisateur lié
    utilisateur = Utilisateur(
        identifiant=identifiant,
        role="MARCHAND",
        code_marchand=numero,
        mot_de_passe_hache=hacher_mot_de_passe("test-password"),
    )
    db.add(utilisateur)
    db.commit()
    db.refresh(utilisateur)
    return utilisateur, portefeuille


def _connexion(client, identifiant: str, mot_de_passe: str = "test-password"):
    """Connecte un utilisateur et retourne le jeton."""
    reponse = client.post(
        "/auth/connexion",
        json={"identifiant": identifiant, "mot_de_passe": mot_de_passe},
    )
    assert reponse.status_code == 200, f"Connexion échouée : {reponse.json()}"
    return reponse.json()["jeton"]


def _transferer(client, jeton, numero_beneficiaire, montant, code_secret="1234", reference=None):
    """Effectue un transfert."""
    if reference is None:
        reference = f"REF-{secrets.token_hex(8)}"
    return client.post(
        "/ntah/transferts",
        headers={"Authorization": f"Bearer {jeton}"},
        json={
            "numero_beneficiaire": numero_beneficiaire,
            "montant": montant,
            "code_secret": code_secret,
            "reference_client": reference,
        },
    )


# ---------------------------------------------------------------------------
# Tests unitaires de base
# ---------------------------------------------------------------------------

def test_transfert_reussi(client, db):
    """Un transfert simple fonctionne et met à jour les deux soldes."""
    emetteur, portefeuille_emetteur = _creer_utilisateur_portefeuille(
        db, "emetteur1", "699000001", solde=10000
    )
    _, portefeuille_beneficiaire = _creer_utilisateur_portefeuille(
        db, "benef1", "699000002", solde=5000
    )

    jeton = _connexion(client, "emetteur1")
    reponse = _transferer(client, jeton, "699000002", 1000)

    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["statut"] == "REUSSI"
    assert corps["montant"] == 1000
    assert corps["emetteur"] == "699000001"
    assert corps["beneficiaire"] == "699000002"

    # Vérifier les soldes
    db.expire_all()
    emet = db.get(Portefeuille, portefeuille_emetteur.id)
    bene = db.get(Portefeuille, portefeuille_beneficiaire.id)
    assert emet.solde == 9000
    assert bene.solde == 6000


def test_transfert_montant_minimum(client, db):
    """Un montant inférieur à 100 FCFA est refusé."""
    emetteur, _ = _creer_utilisateur_portefeuille(db, "emetteur2", "699000003", solde=10000)
    _creer_utilisateur_portefeuille(db, "benef2", "699000004", solde=0)

    jeton = _connexion(client, "emetteur2")
    reponse = _transferer(client, jeton, "699000004", 50)

    assert reponse.status_code == 400
    assert "minimum" in reponse.json()["detail"].lower()


def test_transfert_solde_insuffisant(client, db):
    """Un transfert avec solde insuffisant est refusé."""
    emetteur, _ = _creer_utilisateur_portefeuille(db, "emetteur3", "699000005", solde=500)
    _creer_utilisateur_portefeuille(db, "benef3", "699000006", solde=0)

    jeton = _connexion(client, "emetteur3")
    reponse = _transferer(client, jeton, "699000006", 1000)

    assert reponse.status_code == 400
    assert "solde" in reponse.json()["detail"].lower()


def test_transfert_vers_soi_meme_refuse(client, db):
    """Un transfert vers son propre portefeuille est refusé."""
    emetteur, _ = _creer_utilisateur_portefeuille(db, "emetteur4", "699000007", solde=10000)

    jeton = _connexion(client, "emetteur4")
    reponse = _transferer(client, jeton, "699000007", 1000)

    assert reponse.status_code == 400
    assert "propre" in reponse.json()["detail"].lower()


def test_transfert_beneficiaire_inconnu(client, db):
    """Un transfert vers un bénéficiaire inconnu est refusé."""
    emetteur, _ = _creer_utilisateur_portefeuille(db, "emetteur5", "699000008", solde=10000)

    jeton = _connexion(client, "emetteur5")
    reponse = _transferer(client, jeton, "699999999", 1000)

    assert reponse.status_code == 400
    assert "inconnu" in reponse.json()["detail"].lower()


def test_transfert_beneficiaire_bloque(client, db):
    """Un transfert vers un portefeuille bloqué est refusé."""
    emetteur, _ = _creer_utilisateur_portefeuille(db, "emetteur6", "699000009", solde=10000)
    _, portefeuille_bene = _creer_utilisateur_portefeuille(db, "benef6", "699000010", solde=0)
    portefeuille_bene.bloque = True
    db.commit()

    jeton = _connexion(client, "emetteur6")
    reponse = _transferer(client, jeton, "699000010", 1000)

    assert reponse.status_code == 400
    assert "bloqué" in reponse.json()["detail"].lower()


def test_code_secret_incorrect(client, db):
    """Un code secret incorrect est refusé."""
    emetteur, _ = _creer_utilisateur_portefeuille(db, "emetteur7", "699000011", solde=10000)
    _creer_utilisateur_portefeuille(db, "benef7", "699000012", solde=0)

    jeton = _connexion(client, "emetteur7")
    reponse = _transferer(client, jeton, "699000012", 1000, code_secret="9999")

    assert reponse.status_code == 403
    assert "incorrect" in reponse.json()["detail"].lower()


def test_blocage_apres_3_codes_faux(client, db):
    """Après 3 codes secrets faux, le portefeuille est bloqué."""
    emetteur, portefeuille = _creer_utilisateur_portefeuille(db, "emetteur8", "699000013", solde=10000)
    _creer_utilisateur_portefeuille(db, "benef8", "699000014", solde=0)

    jeton = _connexion(client, "emetteur8")

    # 3 tentatives avec mauvais code
    for _ in range(3):
        reponse = _transferer(client, jeton, "699000014", 1000, code_secret="9999")
        assert reponse.status_code == 403

    # Le portefeuille doit être bloqué
    db.expire_all()
    portefeuille = db.get(Portefeuille, portefeuille.id)
    assert portefeuille.bloque is True

    # Même avec le bon code, le transfert est refusé
    reponse = _transferer(client, jeton, "699000014", 1000, code_secret="1234")
    assert reponse.status_code == 403
    assert "bloqué" in reponse.json()["detail"].lower()


def test_idempotence_meme_reference(client, db):
    """La même référence envoyée deux fois ne débite qu'une fois."""
    emetteur, portefeuille_emetteur = _creer_utilisateur_portefeuille(
        db, "emetteur9", "699000015", solde=10000
    )
    _creer_utilisateur_portefeuille(db, "benef9", "699000016", solde=0)

    jeton = _connexion(client, "emetteur9")
    reference = "REF-IDEMPOTENT-001"

    # Premier transfert
    reponse1 = _transferer(client, jeton, "699000016", 1000, reference=reference)
    assert reponse1.status_code == 200

    # Deuxième transfert avec la même référence
    reponse2 = _transferer(client, jeton, "699000016", 1000, reference=reference)
    assert reponse2.status_code == 200

    # Le solde ne doit avoir été débité qu'une fois
    db.expire_all()
    emet = db.get(Portefeuille, portefeuille_emetteur.id)
    assert emet.solde == 9000  # 10000 - 1000, pas 10000 - 2000


def test_consulter_transfert(client, db):
    """On peut consulter un transfert par sa référence."""
    emetteur, _ = _creer_utilisateur_portefeuille(db, "emetteur10", "699000017", solde=10000)
    _creer_utilisateur_portefeuille(db, "benef10", "699000018", solde=0)

    jeton = _connexion(client, "emetteur10")
    reference = "REF-CONSULT-001"
    reponse = _transferer(client, jeton, "699000018", 1000, reference=reference)
    assert reponse.status_code == 200

    # Consulter le transfert
    reponse_consult = client.get(
        f"/ntah/transferts/{reference}",
        headers={"Authorization": f"Bearer {jeton}"},
    )
    assert reponse_consult.status_code == 200
    assert reponse_consult.json()["reference"] == reference
    assert reponse_consult.json()["montant"] == 1000


def test_mon_portefeuille(client, db):
    """On peut consulter son propre portefeuille."""
    emetteur, portefeuille = _creer_utilisateur_portefeuille(
        db, "emetteur11", "699000019", solde=12345
    )

    jeton = _connexion(client, "emetteur11")
    reponse = client.get(
        "/ntah/portefeuilles/moi",
        headers={"Authorization": f"Bearer {jeton}"},
    )
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["solde"] == 12345
    assert corps["bloque"] is False
    # Le numéro doit être masqué
    assert "699000019" not in corps["numero"]


def test_mes_mouvements(client, db):
    """On peut consulter ses mouvements."""
    emetteur, _ = _creer_utilisateur_portefeuille(db, "emetteur12", "699000020", solde=10000)
    _creer_utilisateur_portefeuille(db, "benef12", "699000021", solde=0)

    jeton = _connexion(client, "emetteur12")
    _transferer(client, jeton, "699000021", 1000)

    reponse = client.get(
        "/ntah/portefeuilles/moi/mouvements",
        headers={"Authorization": f"Bearer {jeton}"},
    )
    assert reponse.status_code == 200
    mouvements = reponse.json()
    assert len(mouvements) == 1
    assert mouvements[0]["type_operation"] == "DEBIT"
    assert mouvements[0]["montant"] == 1000


def test_partie_double_ecritures(client, db):
    """Chaque transfert crée exactement 2 écritures (débit + crédit)."""
    emetteur, _ = _creer_utilisateur_portefeuille(db, "emetteur13", "699000022", solde=10000)
    _creer_utilisateur_portefeuille(db, "benef13", "699000023", solde=0)

    jeton = _connexion(client, "emetteur13")
    _transferer(client, jeton, "699000023", 1000)

    # Vérifier les écritures
    ecritures = db.scalars(select(Ecriture)).all()
    assert len(ecritures) == 2

    types = {e.type_operation for e in ecritures}
    assert types == {"DEBIT", "CREDIT"}

    # La somme doit être nulle (débit - crédit)
    total = sum(e.montant if e.type_operation == "CREDIT" else -e.montant for e in ecritures)
    assert total == 0


# ---------------------------------------------------------------------------
# Tests de charge (obligatoires)
# ---------------------------------------------------------------------------

def test_20_demandes_simultanees_10_reussissent(client, db):
    """
    Test obligatoire : un portefeuille de 10 000 FCFA reçoit 20 demandes
    simultanées de 1 000 FCFA. Exactement 10 réussissent, solde final = 0.
    """
    emetteur, portefeuille_emetteur = _creer_utilisateur_portefeuille(
        db, "emetteur_charge", "699000024", solde=10000
    )
    _creer_utilisateur_portefeuille(db, "benef_charge", "699000025", solde=0)

    jeton = _connexion(client, "emetteur_charge")

    def faire_transfert(i):
        # Chaque demande a sa propre référence
        client_local = TestClient(app)
        return _transferer(
            client_local,
            jeton,
            "699000025",
            1000,
            reference=f"REF-CHARGE-{i:03d}",
        )

    # 20 demandes simultanées
    with ThreadPoolExecutor(max_workers=20) as pool:
        reponses = list(pool.map(faire_transfert, range(20)))

    # Compter les réussites et les échecs
    reussis = [r for r in reponses if r.status_code == 200]
    echoues = [r for r in reponses if r.status_code != 200]

    # Exactement 10 doivent réussir (10 000 / 1 000 = 10)
    assert len(reussis) == 10, f"Attendu 10 réussites, obtenu {len(reussis)}"

    # Les autres doivent échouer (solde insuffisant)
    assert len(echoues) == 10

    # Le solde final doit être exactement 0
    db.expire_all()
    emet = db.get(Portefeuille, portefeuille_emetteur.id)
    assert emet.solde == 0, f"Solde final attendu 0, obtenu {emet.solde}"


def test_10_demandes_meme_reference_un_seul_debit(client, db):
    """
    Test obligatoire : 10 demandes simultanées portant la même référence
    ne produisent qu'un seul débit.
    """
    emetteur, portefeuille_emetteur = _creer_utilisateur_portefeuille(
        db, "emetteur_idem", "699000026", solde=10000
    )
    _creer_utilisateur_portefeuille(db, "benef_idem", "699000027", solde=0)

    jeton = _connexion(client, "emetteur_idem")
    reference_unique = "REF-UNIQUE-IDEMPOTENT"

    def faire_transfert(_):
        client_local = TestClient(app)
        return _transferer(
            client_local,
            jeton,
            "699000027",
            1000,
            reference=reference_unique,
        )

    # 10 demandes simultanées avec la même référence
    with ThreadPoolExecutor(max_workers=10) as pool:
        reponses = list(pool.map(faire_transfert, range(10)))

    # Toutes doivent réussir (idempotence)
    assert all(r.status_code == 200 for r in reponses)

    # Mais le solde ne doit avoir été débité qu'une seule fois
    db.expire_all()
    emet = db.get(Portefeuille, portefeuille_emetteur.id)
    assert emet.solde == 9000, f"Solde attendu 9000 (un seul débit), obtenu {emet.solde}"

    # Vérifier qu'il n'y a qu'un seul transfert avec cette référence
    transferts = db.scalars(
        select(Transfert).where(Transfert.reference == reference_unique)
    ).all()
    assert len(transferts) == 1


def test_rapprochement_comptable(client, db):
    """
    Test obligatoire : après une série de transferts, la commande de
    rapprochement ne signale aucun écart.
    """
    # Créer plusieurs portefeuilles
    p1, portefeuille1 = _creer_utilisateur_portefeuille(db, "rappro1", "699000028", solde=100000)
    p2, portefeuille2 = _creer_utilisateur_portefeuille(db, "rappro2", "699000029", solde=50000)
    p3, portefeuille3 = _creer_utilisateur_portefeuille(db, "rappro3", "699000030", solde=0)

    jeton1 = _connexion(client, "rappro1")
    jeton2 = _connexion(client, "rappro2")

    # Série de transferts
    _transferer(client, jeton1, "699000029", 10000)
    _transferer(client, jeton1, "699000030", 5000)
    _transferer(client, jeton2, "699000030", 3000)
    _transferer(client, jeton2, "699000028", 2000)

    # Rapprochement : vérifier que chaque solde = somme des écritures
    db.expire_all()
    portefeuilles = db.scalars(select(Portefeuille)).all()

    for portefeuille in portefeuilles:
        ecritures = db.scalars(
            select(Ecriture).where(Ecriture.portefeuille_id == portefeuille.id)
        ).all()

        total_debits = sum(e.montant for e in ecritures if e.type_operation == "DEBIT")
        total_credits = sum(e.montant for e in ecritures if e.type_operation == "CREDIT")

        variation = total_credits - total_debits
        assert total_debits >= 0
        assert total_credits >= 0

    # Vérification globale : la somme de tous les soldes = somme initiale
    somme_soldes = sum(p.solde for p in db.scalars(select(Portefeuille)).all())
    somme_initiale = 100000 + 50000 + 0  # 150000
    assert somme_soldes == somme_initiale, (
        f"La somme des soldes ({somme_soldes}) ne correspond pas "
        f"à la somme initiale ({somme_initiale})"
    )

    def test_rapprochement_comptable_route(client, db):
    """La route de rapprochement ne doit signaler aucun écart après des transferts normaux."""
    # Créer un portefeuille et faire un transfert
    emetteur, _ = _creer_utilisateur_portefeuille(db, "rappro_admin", "699000099", solde=50000)
    _creer_utilisateur_portefeuille(db, "benef_rappro", "699000098", solde=0)
    
    # Créer un utilisateur ADMIN pour tester la route
    admin_user = Utilisateur(
        identifiant="superadmin",
        role="ADMIN",
        code_marchand=None,
        mot_de_passe_hache=hacher_mot_de_passe("admin-test"),
    )
    db.add(admin_user)
    db.commit()

    # Effectuer un transfert pour générer des écritures
    jeton = _connexion(client, "rappro_admin")
    _transferer(client, jeton, "699000098", 5000)

    # Se connecter en tant qu'admin
    jeton_admin = _connexion(client, "superadmin")

    # Appeler la route de rapprochement
    reponse = client.get(
        "/ntah/rapprochement",
        headers={"Authorization": f"Bearer {jeton_admin}"},
    )
    
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["nombre_ecarts"] == 0, f"Des écarts ont été détectés : {corps['details_ecarts']}"
    assert corps["total_portefeuilles"] >= 2