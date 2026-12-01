# Racine pytest : garantit que le package app est importable depuis backend/
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

# Environnement de test : secret déterministe et base dédiée.
os.environ["JWT_SECRET"] = "secret-pour-les-tests-saamaya-32"
os.environ["ADMIN_PASSWORD"] = "admin-test"
os.environ["MARCHAND_00010108_PASSWORD"] = "alpha-test"
os.environ["MARCHAND_00010207_PASSWORD"] = "gamma-test"
os.environ["COOKIE_SECURE"] = "false"
if os.environ.get("TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]

import pytest


@pytest.fixture(scope="session")
def _schema():
    if not os.environ.get("TEST_DATABASE_URL"):
        pytest.fail(
            "TEST_DATABASE_URL manquante : créez une base de test PostgreSQL "
            "et renseignez-la dans backend/.env (voir .env.example)."
        )
    from alembic import command
    from alembic.config import Config

    # CORRECT : conftest.py et alembic.ini sont tous les deux dans backend/
    command.upgrade(Config(str(Path(__file__).parent / "alembic.ini")), "head")


@pytest.fixture()
def db(_schema):
    from sqlalchemy import text

    from app.database import SessionLocal, engine
    from app.init_db import initialiser

    with engine.begin() as connexion:
        # AJOUT des nouvelles tables de l'exercice 4 pour éviter les UniqueViolation
        connexion.execute(
            text(
                "TRUNCATE import_lignes, imports, paiements, tentatives_connexion, tentatives_ip, "
                "journal_audit, utilisateurs, marchands, portefeuilles, transferts, ecritures "
                "RESTART IDENTITY CASCADE"
            )
        )
    initialiser()
    with SessionLocal() as session:
        yield session


@pytest.fixture()
def client(db):
    from fastapi.testclient import TestClient
    from app.main import app

    c = TestClient(app)
    # IP fixe pour tous les tests (isole les compteurs IP des autres sessions)
    c.headers["X-Forwarded-For"] = "10.0.0.1"
    return c