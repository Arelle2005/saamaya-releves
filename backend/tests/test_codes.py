"""Tests pour les codes marchands (Exercice 3)."""
from app.codes import code_marchand_valide, generer_code_marchand


def test_code_valide_exemple():
    """L'exemple du sujet doit être valide."""
    assert code_marchand_valide("04829131") is True


def test_code_invalide_chiffre_controle():
    """Si on change le dernier chiffre, c'est invalide."""
    assert code_marchand_valide("04829132") is False


def test_code_trop_court_6_chiffres():
    """Les anciens codes à 6 chiffres sont rejetés."""
    assert code_marchand_valide("048291") is False


def test_code_avec_lettres():
    """Les lettres ne sont pas acceptées."""
    assert code_marchand_valide("0482913A") is False


def test_generer_code_longueur_et_validite():
    """10 codes générés doivent tous faire 8 chiffres et être valides."""
    for _ in range(10):
        code = generer_code_marchand()
        assert len(code) == 8
        assert code.isdigit()
        assert code_marchand_valide(code) is True


def test_generer_code_imprevisible():
    """100 codes générés ne doivent jamais avoir de doublons."""
    codes = {generer_code_marchand() for _ in range(100)}
    assert len(codes) == 100