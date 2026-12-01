"""Transferts entre portefeuilles N'tah (Exercice 4)."""

import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit import BLOQUE, CONNEXION, SUCCES, adresse_ip, enregistrer
from app.deps import get_session, utilisateur_courant
from app.erreurs import ErreurReponse
from app.masquage import masquer_telephone
from app.models import Ecriture, Portefeuille, Transfert, Utilisateur
from app.securite import hacher_mot_de_passe, verifier_mot_de_passe
from app.deps import admin_requis

router = APIRouter(prefix="/ntah", tags=["ntah"])

MONTANT_MIN_TRANSFERT = 100
MAX_ECHECS_CODE_SECRET = 3


class TransfertDemande(BaseModel):
    numero_beneficiaire: str = Field(description="Numéro du bénéficiaire (9 chiffres, commence par 6).")
    montant: int = Field(description="Montant en FCFA (minimum 100).")
    code_secret: str = Field(description="Code secret à 4 chiffres de l'émetteur.")
    reference_client: str = Field(description="Référence fournie par l'application cliente.")


class TransfertReponse(BaseModel):
    reference: str
    statut: str
    montant: int
    emetteur: str
    beneficiaire: str
    date_heure: datetime


class PortefeuilleReponse(BaseModel):
    numero: str
    solde: int
    bloque: bool


class MouvementReponse(BaseModel):
    reference: str
    type_operation: str
    montant: int
    date_heure: datetime
    contrepartie: str


def _verifier_code_secret(session: Session, portefeuille: Portefeuille, code: str, ip: str) -> None:
    if portefeuille.bloque:
        raise HTTPException(status_code=403, detail="Portefeuille bloqué. Contactez un administrateur.")

    if not verifier_mot_de_passe(code, portefeuille.code_secret_hache):
        portefeuille.echecs_code_secret += 1
        if portefeuille.echecs_code_secret >= MAX_ECHECS_CODE_SECRET:
            portefeuille.bloque = True
            enregistrer(session, CONNEXION, portefeuille.numero, BLOQUE, ip,
                       f"portefeuille bloqué après {MAX_ECHECS_CODE_SECRET} codes secrets incorrects")
        session.commit()
        raise HTTPException(
            status_code=403,
            detail=f"Code secret incorrect. {max(0, MAX_ECHECS_CODE_SECRET - portefeuille.echecs_code_secret)} essai(s) restant(s)."
        )
    
    portefeuille.echecs_code_secret = 0
    session.commit()


@router.post(
    "/transferts",
    response_model=TransfertReponse,
    summary="Effectuer un transfert",
    description="Transfère un montant d'un portefeuille à un autre. L'émetteur est extrait du jeton.",
    responses={
        400: {"model": ErreurReponse, "description": "Montant invalide, bénéficiaire inconnu, solde insuffisant."},
        401: {"model": ErreurReponse, "description": "Non authentifié."},
        403: {"model": ErreurReponse, "description": "Code secret incorrect ou portefeuille bloqué."},
    },
)
def effectuer_transfert(
    demande: TransfertDemande,
    request: Request,
    session: Session = Depends(get_session),
    utilisateur: Utilisateur = Depends(utilisateur_courant),
):
    ip = adresse_ip(request)

    if demande.montant < MONTANT_MIN_TRANSFERT:
        raise HTTPException(status_code=400, detail=f"Montant minimum : {MONTANT_MIN_TRANSFERT} FCFA.")

    emetteur = session.scalar(select(Portefeuille).where(Portefeuille.numero == utilisateur.code_marchand))
    if emetteur is None:
        raise HTTPException(status_code=400, detail="Portefeuille émetteur introuvable.")

    _verifier_code_secret(session, emetteur, demande.code_secret, ip)

    beneficiaire = session.scalar(select(Portefeuille).where(Portefeuille.numero == demande.numero_beneficiaire))
    if beneficiaire is None:
        raise HTTPException(status_code=400, detail="Bénéficiaire inconnu.")
    if beneficiaire.bloque:
        raise HTTPException(status_code=400, detail="Le bénéficiaire est bloqué.")
    if emetteur.id == beneficiaire.id:
        raise HTTPException(status_code=400, detail="Impossible de transférer vers son propre portefeuille.")

    transfert_existant = session.scalar(select(Transfert).where(Transfert.reference == demande.reference_client))
    if transfert_existant is not None:
        emet = session.get(Portefeuille, transfert_existant.emetteur_id)
        bene = session.get(Portefeuille, transfert_existant.beneficiaire_id)
        return TransfertReponse(
            reference=transfert_existant.reference, statut=transfert_existant.statut,
            montant=transfert_existant.montant, emetteur=emet.numero, beneficiaire=bene.numero,
            date_heure=transfert_existant.date_heure,
        )

    maintenant = datetime.now(timezone.utc)
    transfert = Transfert(
        reference=demande.reference_client, emetteur_id=emetteur.id,
        beneficiaire_id=beneficiaire.id, montant=demande.montant, statut="REUSSI", date_heure=maintenant
    )
    
    try:
        session.add(transfert)
        session.flush()

        # MISE À JOUR ATOMIQUE (Débit) : La base de données verrouille la ligne, 
        # vérifie que le solde est suffisant, et débite en une seule opération indivisible.
        stmt_debit = (
            update(Portefeuille)
            .where(Portefeuille.id == emetteur.id, Portefeuille.solde >= demande.montant)
            .values(solde=Portefeuille.solde - demande.montant)
        )
        result_debit = session.execute(stmt_debit)
        
        if result_debit.rowcount == 0:
            raise HTTPException(status_code=400, detail="Solde insuffisant.")

        # MISE À JOUR (Crédit)
        stmt_credit = (
            update(Portefeuille)
            .where(Portefeuille.id == beneficiaire.id)
            .values(solde=Portefeuille.solde + demande.montant)
        )
        session.execute(stmt_credit)

        # Écritures comptables (partie double)
        session.add_all([
            Ecriture(transfert_id=transfert.id, portefeuille_id=emetteur.id, type_operation="DEBIT", montant=demande.montant, date_heure=maintenant),
            Ecriture(transfert_id=transfert.id, portefeuille_id=beneficiaire.id, type_operation="CREDIT", montant=demande.montant, date_heure=maintenant)
        ])

        session.commit()
        
    except IntegrityError:
        session.rollback()
        transfert_existant = session.scalar(select(Transfert).where(Transfert.reference == demande.reference_client))
        if transfert_existant:
            emet = session.get(Portefeuille, transfert_existant.emetteur_id)
            bene = session.get(Portefeuille, transfert_existant.beneficiaire_id)
            return TransfertReponse(
                reference=transfert_existant.reference, statut=transfert_existant.statut,
                montant=transfert_existant.montant, emetteur=emet.numero, beneficiaire=bene.numero,
                date_heure=transfert_existant.date_heure,
            )
        raise
    except HTTPException:
        session.rollback()
        raise

    enregistrer(session, CONNEXION, emetteur.numero, SUCCES, ip,
               f"transfert de {demande.montant} FCFA vers {beneficiaire.numero}")

    return TransfertReponse(
        reference=transfert.reference, statut=transfert.statut, montant=transfert.montant,
        emetteur=emetteur.numero, beneficiaire=beneficiaire.numero, date_heure=transfert.date_heure
    )


@router.get(
    "/transferts/{reference}",
    response_model=TransfertReponse,
    summary="Consulter un transfert",
    description="Récupère les détails d'un transfert à partir de sa référence.",
    responses={
        401: {"model": ErreurReponse, "description": "Non authentifié."},
        404: {"model": ErreurReponse, "description": "Transfert introuvable."},
    },
)
def consulter_transfert(
    reference: str,
    session: Session = Depends(get_session),
    utilisateur: Utilisateur = Depends(utilisateur_courant),
):
    transfert = session.scalar(select(Transfert).where(Transfert.reference == reference))
    if not transfert:
        raise HTTPException(status_code=404, detail="Transfert introuvable.")
    
    emetteur = session.get(Portefeuille, transfert.emetteur_id)
    beneficiaire = session.get(Portefeuille, transfert.beneficiaire_id)
    
    if utilisateur.code_marchand not in [emetteur.numero, beneficiaire.numero]:
        raise HTTPException(status_code=403, detail="Accès refusé.")
    
    return TransfertReponse(reference=transfert.reference, statut=transfert.statut, montant=transfert.montant,
                            emetteur=emetteur.numero, beneficiaire=beneficiaire.numero, date_heure=transfert.date_heure)


@router.get(
    "/portefeuilles/moi",
    response_model=PortefeuilleReponse,
    summary="Mon portefeuille",
    description="Récupère les informations du portefeuille de l'utilisateur authentifié.",
    responses={
        401: {"model": ErreurReponse, "description": "Non authentifié."},
    },
)
def mon_portefeuille(
    session: Session = Depends(get_session),
    utilisateur: Utilisateur = Depends(utilisateur_courant),
):
    portefeuille = session.scalar(select(Portefeuille).where(Portefeuille.numero == utilisateur.code_marchand))
    if not portefeuille:
        raise HTTPException(status_code=404, detail="Portefeuille introuvable.")
    return PortefeuilleReponse(numero=masquer_telephone(portefeuille.numero), solde=portefeuille.solde, bloque=portefeuille.bloque)


@router.get(
    "/portefeuilles/moi/mouvements",
    response_model=list[MouvementReponse],
    summary="Mes mouvements",
    description="Récupère l'historique des mouvements du portefeuille de l'utilisateur authentifié.",
    responses={
        401: {"model": ErreurReponse, "description": "Non authentifié."},
    },
)
def mes_mouvements(
    session: Session = Depends(get_session),
    utilisateur: Utilisateur = Depends(utilisateur_courant),
):
    portefeuille = session.scalar(select(Portefeuille).where(Portefeuille.numero == utilisateur.code_marchand))
    if not portefeuille:
        raise HTTPException(status_code=404, detail="Portefeuille introuvable.")
    
    ecritures = session.scalars(select(Ecriture).where(Ecriture.portefeuille_id == portefeuille.id).order_by(Ecriture.date_heure.desc())).all()
    mouvements = []
    for ecriture in ecritures:
        transfert = session.get(Transfert, ecriture.transfert_id)
        contrepartie_id = transfert.beneficiaire_id if ecriture.type_operation == "DEBIT" else transfert.emetteur_id
        contrepartie = session.get(Portefeuille, contrepartie_id)
        mouvements.append(MouvementReponse(reference=transfert.reference, type_operation=ecriture.type_operation,
                                           montant=ecriture.montant, date_heure=ecriture.date_heure,
                                           contrepartie=masquer_telephone(contrepartie.numero)))
    return mouvements



class EcartReponse(BaseModel):
    portefeuille_numero: str
    solde_en_base: int
    solde_calcule: int
    ecart: int

class RapprochementReponse(BaseModel):
    total_portefeuilles: int
    nombre_ecarts: int
    details_ecarts: list[EcartReponse]


@router.get(
    "/rapprochement",
    response_model=RapprochementReponse,
    summary="Commande de rapprochement comptable",
    description="Vérifie que le solde de chaque portefeuille correspond à la somme de ses écritures (Crédit - Débit). Réservé aux administrateurs.",
    responses={
        401: {"model": ErreurReponse, "description": "Non authentifié."},
        403: {"model": ErreurReponse, "description": "Accès réservé à l'administrateur."},
    },
)
def rapprochement_comptable(
    session: Session = Depends(get_session),
    admin: Utilisateur = Depends(admin_requis),
):
    portefeuilles = session.scalars(select(Portefeuille)).all()
    ecarts = []

    for pf in portefeuilles:
        ecritures = session.scalars(
            select(Ecriture).where(Ecriture.portefeuille_id == pf.id)
        ).all()

        total_credits = sum(e.montant for e in ecritures if e.type_operation == "CREDIT")
        total_debits = sum(e.montant for e in ecritures if e.type_operation == "DEBIT")

        solde_theorique = total_credits - total_debits

        # S'il y a un écart, on le signale
        if pf.solde != solde_theorique:
            ecarts.append(
                EcartReponse(
                    portefeuille_numero=masquer_telephone(pf.numero),
                    solde_en_base=pf.solde,
                    solde_calcule=solde_theorique,
                    ecart=pf.solde - solde_theorique,
                )
            )

    return RapprochementReponse(
        total_portefeuilles=len(portefeuilles),
        nombre_ecarts=len(ecarts),
        details_ecarts=ecarts,
    )