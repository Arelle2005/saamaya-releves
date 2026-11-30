"""Tests pour le blocage par adresse IP (Exercice 2)."""

from app.tentatives import MAX_TENTATIVES_IP


def post_connexion(client, identifiant="admin", mot_de_passe="admin-test", ip="10.0.0.1"):
    """Fait une requête de connexion avec une IP spécifique."""
    return client.post(
        "/auth/connexion",
        json={"identifiant": identifiant, "mot_de_passe": mot_de_passe},
        headers={"X-Forwarded-For": ip},
    )


def test_blocage_ip_apres_20_echecs(client):
    """Après 20 échecs depuis la même IP, la connexion renvoie 429."""
    ip_test = "10.0.0.1"
    
    for _ in range(MAX_TENTATIVES_IP):
        reponse = post_connexion(client, mot_de_passe="faux", ip=ip_test)
        assert reponse.status_code in [401, 403, 429]
    
    reponse = post_connexion(client, mot_de_passe="faux", ip=ip_test)
    assert reponse.status_code == 429
    assert "Retry-After" in reponse.headers


def test_429_ne_verifie_pas_le_mot_de_passe(client):
    """Quand l'IP est bloquée, même le bon mot de passe renvoie 429."""
    ip_test = "10.0.0.2"
    
    for _ in range(MAX_TENTATIVES_IP):
        post_connexion(client, mot_de_passe="faux", ip=ip_test)
    
    reponse = post_connexion(client, mot_de_passe="admin-test", ip=ip_test)
    assert reponse.status_code == 429


def test_429_ne_revele_pas_si_identifiant_existe(client):
    """La réponse 429 est identique quel que soit l'identifiant."""
    ip_test = "10.0.0.3"
    
    for _ in range(MAX_TENTATIVES_IP):
        post_connexion(client, "inconnu", "faux", ip=ip_test)
    
    reponse_admin = post_connexion(client, "admin", "admin-test", ip=ip_test)
    reponse_inconnu = post_connexion(client, "inexistant", "peu-importe", ip=ip_test)
    
    assert reponse_admin.status_code == 429
    assert reponse_inconnu.status_code == 429
    assert reponse_admin.json()["detail"] == reponse_inconnu.json()["detail"]


def test_succes_efface_compteur_ip(client):
    """Une connexion réussie remet le compteur IP à zéro."""
    ip_test = "10.0.0.99"
    
    for _ in range(5):
        post_connexion(client, "inconnu", "faux", ip=ip_test)
    
    reponse = post_connexion(client, "admin", "admin-test", ip=ip_test)
    assert reponse.status_code == 200
    
    for _ in range(MAX_TENTATIVES_IP):
        reponse = post_connexion(client, "inconnu", "faux", ip=ip_test)
        assert reponse.status_code != 429