"""Initialisation des marchands et des comptes : python -m app.init_db.

Idempotent : relancer la commande ne cree pas de doublons et ne modifie
pas les mots de passe existants.
"""

import bcrypt
from sqlalchemy import select

from app.config import variable_obligatoire
from app.database import SessionLocal
from app.models import Marchand, Utilisateur

MARCHANDS = [
    ("00010108", "Boutique Alpha"),
    ("00010207", "Pharmacie Gamma"),
]


def hacher(mot_de_passe: str) -> str:
    return bcrypt.hashpw(mot_de_passe.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def initialiser() -> None:
    comptes = [
        ("admin", "ADMIN", None, variable_obligatoire("ADMIN_PASSWORD")),
        ("00010108", "MARCHAND", "00010108", variable_obligatoire("MARCHAND_00010108_PASSWORD")),
        ("00010207", "MARCHAND", "00010207", variable_obligatoire("MARCHAND_00010207_PASSWORD")),
    ]

    with SessionLocal() as session:
        for code, nom in MARCHANDS:
            if session.get(Marchand, code) is None:
                session.add(Marchand(code=code, nom=nom))
                print(f"Marchand créé : {code} — {nom}")
            else:
                print(f"Marchand déjà présent : {code}")

        for identifiant, role, code_marchand, mot_de_passe in comptes:
            existant = session.scalar(
                select(Utilisateur).where(Utilisateur.identifiant == identifiant)
            )
            if existant is None:
                session.add(
                    Utilisateur(
                        identifiant=identifiant,
                        role=role,
                        code_marchand=code_marchand,
                        mot_de_passe_hache=hacher(mot_de_passe),
                    )
                )
                print(f"Compte créé : {identifiant} ({role})")
            else:
                print(f"Compte déjà présent : {identifiant}")

        session.commit()
    print("Initialisation terminée.")


if __name__ == "__main__":
    initialiser()
