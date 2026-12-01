from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Marchand(Base):
    __tablename__ = "marchands"

    code: Mapped[str] = mapped_column(String(10), primary_key=True)
    nom: Mapped[str] = mapped_column(String(100))


class Utilisateur(Base):
    __tablename__ = "utilisateurs"
    __table_args__ = (
        CheckConstraint("role IN ('ADMIN', 'MARCHAND')", name="ck_utilisateurs_role"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    identifiant: Mapped[str] = mapped_column(String(50), unique=True)
    role: Mapped[str] = mapped_column(String(10))
    code_marchand: Mapped[str | None] = mapped_column(ForeignKey("marchands.code"))
    mot_de_passe_hache: Mapped[str] = mapped_column(String(100))


class TentativeConnexion(Base):
    """Échecs de connexion par identifiant, y compris pour les identifiants inconnus.

    Une ligne par identifiant essayé : un compte qui n'existe pas se bloque exactement
    comme un compte réel, donc on ne peut pas deviner quels comptes existent.
    """

    __tablename__ = "tentatives_connexion"
    __table_args__ = (Index("ix_tentatives_derniere", "derniere_tentative"),)

    identifiant: Mapped[str] = mapped_column(String(50), primary_key=True)
    echecs: Mapped[int] = mapped_column(Integer)
    bloque_jusqua: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    derniere_tentative: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Paiement(Base):
    __tablename__ = "paiements"
    __table_args__ = (
        CheckConstraint(
            "statut IN ('CONFIRME', 'EN_ATTENTE', 'REFUSE')", name="ck_paiements_statut"
        ),
        # Index composite : toutes les requetes marchand filtrent par code + periode
        Index("ix_paiements_marchand_date", "code_marchand", "date_heure"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(50), unique=True)
    date_heure: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    code_marchand: Mapped[str] = mapped_column(ForeignKey("marchands.code"))
    telephone_payeur: Mapped[str] = mapped_column(String(9))
    # Montants en FCFA : entiers uniquement, jamais de flottants
    montant: Mapped[int] = mapped_column(Integer)
    frais_reseau: Mapped[int | None] = mapped_column(Integer)
    commission: Mapped[int | None] = mapped_column(Integer)
    net: Mapped[int | None] = mapped_column(Integer)
    statut: Mapped[str] = mapped_column(String(15))


class Import(Base):
    __tablename__ = "imports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    auteur: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    lignes_lues: Mapped[int] = mapped_column(Integer)
    lignes_importees: Mapped[int] = mapped_column(Integer)
    lignes_deja_presentes: Mapped[int] = mapped_column(Integer)
    lignes_rejetees: Mapped[int] = mapped_column(Integer)


class ImportLigne(Base):
    __tablename__ = "import_lignes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    import_id: Mapped[int] = mapped_column(ForeignKey("imports.id"))
    numero_ligne: Mapped[int] = mapped_column(Integer)
    reference: Mapped[str | None] = mapped_column(String(50))
    motif_rejet: Mapped[str | None] = mapped_column(String(200))


class JournalAudit(Base):
    """Journal d'audit : une ligne par connexion (réussie, échouée, bloquée) et par import.

    Aucun mot de passe n'y est jamais écrit. L'identifiant est celui qui a été saisi,
    tronqué à 50 caractères.
    """

    __tablename__ = "journal_audit"
    __table_args__ = (Index("ix_journal_audit_date", "date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    type: Mapped[str] = mapped_column(String(20))  # CONNEXION ou IMPORT
    identifiant: Mapped[str | None] = mapped_column(String(50))
    ip: Mapped[str | None] = mapped_column(String(45))  # 45 caractères = taille d'une adresse IPv6
    resultat: Mapped[str] = mapped_column(String(10))  # SUCCES, ECHEC ou BLOQUE
    details: Mapped[str | None] = mapped_column(String(200))

class TentativeIP(Base):
    """Échecs de connexion par adresse IP.
    
    Blocage après 20 échecs en 15 minutes.
    Une ligne par adresse IP essayée.
    """

    __tablename__ = "tentatives_ip"
    __table_args__ = (Index("ix_tentatives_ip_derniere", "derniere_tentative"),)

    adresse_ip: Mapped[str] = mapped_column(String(45), primary_key=True)
    echecs: Mapped[int] = mapped_column(Integer)
    bloque_jusqua: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    derniere_tentative: Mapped[datetime] = mapped_column(DateTime(timezone=True))

# ============================================================================
# Exercice 4 : Transferts N'tah (portefeuilles électroniques)
# ============================================================================

class Portefeuille(Base):
    """Portefeuille d'un client N'tah. Identifié par son numéro de téléphone."""
    __tablename__ = "portefeuilles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    numero: Mapped[str] = mapped_column(String(9), unique=True)  # 6XXXXXXXX
    solde: Mapped[int] = mapped_column(Integer, default=0)
    # Solde jamais négatif : contrainte CHECK en base
    __table_args__ = (
        CheckConstraint("solde >= 0", name="ck_portefeuilles_solde_positif"),
    )
    code_secret_hache: Mapped[str] = mapped_column(String(100))
    echecs_code_secret: Mapped[int] = mapped_column(Integer, default=0)
    bloque: Mapped[bool] = mapped_column(default=False)


class Transfert(Base):
    """Un transfert entre deux portefeuilles. La référence est unique (idempotence)."""
    __tablename__ = "transferts"
    __table_args__ = (
        CheckConstraint("montant >= 100", name="ck_transferts_montant_minimum"),
        Index("ix_transferts_emetteur", "emetteur_id"),
        Index("ix_transferts_beneficiaire", "beneficiaire_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(50), unique=True)  # idempotence
    emetteur_id: Mapped[int] = mapped_column(ForeignKey("portefeuilles.id"))
    beneficiaire_id: Mapped[int] = mapped_column(ForeignKey("portefeuilles.id"))
    montant: Mapped[int] = mapped_column(Integer)
    statut: Mapped[str] = mapped_column(String(20))  # REUSSI, ECHEC_CODE, ECHEC_SOLDE
    date_heure: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Ecriture(Base):
    """Écriture comptable (partie double). Une par portefeuille concerné."""
    __tablename__ = "ecritures"
    __table_args__ = (
        CheckConstraint("type_operation IN ('DEBIT', 'CREDIT')", name="ck_ecritures_type"),
        Index("ix_ecritures_portefeuille", "portefeuille_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transfert_id: Mapped[int] = mapped_column(ForeignKey("transferts.id"))
    portefeuille_id: Mapped[int] = mapped_column(ForeignKey("portefeuilles.id"))
    type_operation: Mapped[str] = mapped_column(String(10))  # DEBIT ou CREDIT
    montant: Mapped[int] = mapped_column(Integer)  # toujours positif
    date_heure: Mapped[datetime] = mapped_column(DateTime(timezone=True))