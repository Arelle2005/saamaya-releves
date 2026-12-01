"""Génération et validation des codes marchands à 8 chiffres (Luhn)."""
import secrets


def _somme_luhn(chiffres: str) -> int:
    """Calcule la somme de contrôle de Luhn pour une chaîne de chiffres."""
    total = 0
    # On parcourt de droite à gauche
    for i, char in enumerate(reversed(chiffres)):
        n = int(char)
        # On double un chiffre sur deux (positions impaires en partant de la droite)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9  # équivalent à additionner les chiffres (ex: 18 -> 1+8=9)
        total += n
    return total


def code_marchand_valide(code: str) -> bool:
    """Vérifie si un code à 8 chiffres est valide selon Luhn."""
    if not code.isdigit() or len(code) != 8:
        return False
    return _somme_luhn(code) % 10 == 0


def generer_code_marchand() -> str:
    """Génère un code marchand à 8 chiffres, imprévisible et valide."""
    # 7 chiffres aléatoires (de 0000000 à 9999999)
    payload = f"{secrets.randbelow(10_000_000):07d}"
    
    # On calcule la somme comme si le dernier chiffre était 0
    somme_partielle = _somme_luhn(payload + "0")
    
    # Le chiffre de contrôle est ce qu'il faut ajouter pour que le total soit un multiple de 10
    check = (10 - (somme_partielle % 10)) % 10
    
    return payload + str(check)