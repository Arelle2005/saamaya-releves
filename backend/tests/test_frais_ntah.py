import pytest
from app.frais import frais_ntah


# --- tranches ---

def test_tranche_100_a_499_app():
    # 1% + 25 FCFA
    assert frais_ntah(100, "app") == 26      # 1 + 25
    assert frais_ntah(300, "app") == 28      # 3 + 25
    assert frais_ntah(499, "app") == 30      # 5 (arrondi sup de 4.99) + 25

def test_tranche_500_a_250000_app():
    # 1% + 50 FCFA
    assert frais_ntah(500, "app") == 55
    assert frais_ntah(250_000, "app") == 2_550

def test_tranche_250001_a_5000000_app():
    # 0.90% + 50 FCFA
    assert frais_ntah(250_001, "app") == 2_301
    assert frais_ntah(5_000_000, "app") == 45_050

def test_tranche_5000001_a_100000000_app():
    # 0.80% + 50 FCFA
    assert frais_ntah(5_000_001, "app") == 40_051
    assert frais_ntah(100_000_000, "app") == 800_050

# --- canal ussd ---

def test_canal_ussd():
    # le forfait de la tranche 100-499 est 25, mais le minimum USSD est 50
    # 100 FCFA : 1% (1) + 25 = 26 -> minimum 50
    assert frais_ntah(100, "ussd") == 50
    # 300 FCFA : 1% (3) + 25 = 28 -> minimum 50
    assert frais_ntah(300, "ussd") == 50
    # 500 FCFA : on change de tranche (forfait 50), 1% (5) + 50 = 55 -> pas de minimum
    assert frais_ntah(500, "ussd") == 55

# --- erreurs ---

def test_montant_trop_faible():
    with pytest.raises(ValueError, match="Montant hors grille"):
        frais_ntah(50, "app")
    with pytest.raises(ValueError, match="Montant hors grille"):
        frais_ntah(99, "app")

def test_montant_trop_eleve():
    with pytest.raises(ValueError, match="Montant hors grille"):
        frais_ntah(100_000_001, "app")

def test_canal_inconnu():
    with pytest.raises(ValueError, match="Canal inconnu"):
        frais_ntah(1000, "web")
    with pytest.raises(ValueError, match="Canal inconnu"):
        frais_ntah(1000, "")

# --- le piège de la grille ---

def test_piege_250000_vs_250001():
    # 250 001 FCFA coûte MOINS cher que 250 000 FCFA
    # c'est une anomalie de la grille
    assert frais_ntah(250_000, "app") == 2_550
    assert frais_ntah(250_001, "app") == 2_301
    assert frais_ntah(250_001, "app") < frais_ntah(250_000, "app")