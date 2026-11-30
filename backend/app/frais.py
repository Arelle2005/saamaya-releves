"""Calcul des frais réseau, de la commission et du net. Uniquement des entiers."""

COMMISSION_FCFA = 50

# (montant_min, montant_max, diviseur, plafond)
# 1 % -> diviseur 100 ; 0,5 % -> diviseur 200. Pas de flottant.
TRANCHES = [
    (500, 250_000, 100, 1_000),
    (250_001, 5_000_000, 100, 5_000),
    (5_000_001, 100_000_000, 200, 25_000),
]


def frais_reseau(montant: int) -> int:
    for minimum, maximum, diviseur, plafond in TRANCHES:
        if minimum <= montant <= maximum:
            # Arrondi au franc le plus proche, 0,5 vers le haut : (m + d/2) // d
            arrondi = (montant + diviseur // 2) // diviseur
            return min(arrondi, plafond)
    raise ValueError("Montant hors tranche : doit être compris entre 500 et 100 000 000 FCFA.")


def calculer_frais_commission_net(
    montant: int, statut: str
) -> tuple[int | None, int | None, int | None]:
    # Seuls les paiements confirmés portent des frais ; les autres restent NULL
    if statut != "CONFIRME":
        return (None, None, None)
    frais = frais_reseau(montant)
    return (frais, COMMISSION_FCFA, montant - frais - COMMISSION_FCFA)

# Frais N'tah pour les paiements reçus par un marchand
# canal = "app" (application mobile) ou "ussd" (code USSD)

# (min, max, numerateur, denominateur, forfait)
# ex: 1% = 1/100, 0.90% = 9/1000, 0.80% = 8/1000
TRANCHES_NTAH = [
    (100, 499, 1, 100, 25),
    (500, 250_000, 1, 100, 50),
    (250_001, 5_000_000, 9, 1000, 50),
    (5_000_001, 100_000_000, 8, 1000, 50),
]

MINIMUM_NTAH = {"app": 25, "ussd": 50}


def frais_ntah(montant: int, canal: str) -> int:
    # on vérifie d'abord le canal
    if canal not in MINIMUM_NTAH:
        raise ValueError(f"Canal inconnu : '{canal}'. Attendu : 'app' ou 'ussd'.")

    # on vérifie le montant (la grille va de 100 à 100 000 000)
    if montant < 100 or montant > 100_000_000:
        raise ValueError(
            f"Montant hors grille : {montant} FCFA. "
            "Doit être entre 100 et 100 000 000 FCFA."
        )

    # on cherche la bonne tranche
    for mini, maxi, num, den, forfait in TRANCHES_NTAH:
        if mini <= montant <= maxi:
            break
    else:
        # normalement on ne devrait jamais arriver ici
        raise ValueError(f"Aucune tranche pour {montant} FCFA.")

    # part en pourcentage, arrondie au franc supérieur
    # astuce : + (den - 1) avant de diviser pour arrondir vers le haut
    part = (montant * num + den - 1) // den

    # on ajoute le forfait
    total = part + forfait

    # on applique le minimum selon le canal
    return max(total, MINIMUM_NTAH[canal])