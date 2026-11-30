import pytest

from app.core.config import ConfigOutils
from app.tools.classifier_ip import classifier_ip

EXEMPLE = "réservée aux exemples, hors des réseaux privés"


def classer(texte, entrees_max=50):
    return classifier_ip(texte, ConfigOutils(entrees_max=entrees_max))


@pytest.mark.parametrize(
    ("adresse", "categorie"),
    [
        # Les attaquants des scénarios d'évaluation : Python les dit « privées », ce qui serait faux.
        ("198.51.100.7", EXEMPLE),
        ("192.0.2.14", EXEMPLE),
        ("203.0.113.45", EXEMPLE),
        ("2001:db8::1", EXEMPLE),
        ("10.0.4.23", "privée"),
        ("172.16.0.1", "privée"),
        ("192.168.1.10", "privée"),
        ("fd00::1", "privée"),
        ("127.0.0.1", "bouclage (la machine elle-même)"),
        ("::1", "bouclage (la machine elle-même)"),
        ("169.254.1.1", "lien local"),
        ("fe80::1", "lien local"),
        ("224.0.0.1", "multidiffusion"),
        ("0.0.0.0", "non spécifiée"),
        ("100.64.0.1", "partagée entre abonnés d'un fournisseur (CGNAT)"),
        ("8.8.8.8", "publique"),
        ("172.32.0.1", "publique"),
        ("2606:4700:4700::1111", "publique"),
        ("240.0.0.1", "réservée"),
    ],
)
def test_chaque_adresse_recoit_sa_categorie(adresse, categorie):
    resultat = classer(f"Connexion depuis {adresse} refusée")

    assert (resultat.outil, resultat.statut) == ("classifier_ip", "ok")
    assert resultat.donnees["adresses"] == [{"adresse": adresse, "categorie": categorie}]


def test_une_adresse_ipv4_ecrite_en_ipv6_est_classee_par_sa_partie_ipv4():
    resultat = classer("vu depuis ::ffff:10.0.0.1")

    assert resultat.donnees["adresses"] == [{"adresse": "10.0.0.1", "categorie": "privée"}]


def test_le_texte_exact_est_garde_sans_doublon_dans_l_ordre_du_message():
    # Le marqueur est calculé sur la chaîne exacte : la réécrire casserait le lien avec le message.
    resultat = classer("8.8.8.8 puis 2001:DB8::AB, encore 8.8.8.8 et 2001:DB8::AB")

    assert [a["adresse"] for a in resultat.donnees["adresses"]] == ["8.8.8.8", "2001:DB8::AB"]


def test_sans_adresse_l_outil_n_a_rien_trouve():
    resultat = classer("Un e-mail bizarre, version 12.4 du logiciel")

    assert (resultat.statut, resultat.donnees) == ("rien_trouve", {})


def test_les_adresses_en_trop_sont_ecartees_entieres_et_comptees():
    resultat = classer("10.0.0.1 10.0.0.2 10.0.0.3 10.0.0.2", entrees_max=2)

    assert [a["adresse"] for a in resultat.donnees["adresses"]] == ["10.0.0.1", "10.0.0.2"]
    assert resultat.donnees["adresses_non_listees"] == 1
