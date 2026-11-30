import pytest

from app.core.config import ConfigOutils
from app.tools.classifier_ip import classifier_ip
from tests.faux import ADRESSE_D_EXEMPLE as EXEMPLE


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


@pytest.mark.parametrize("texte", [
    '"Mozilla/5.0 (Windows NT 10.0) Chrome/120.0.0.0 Safari/537.36"',  # versions du navigateur
    "OID 1.3.6.1.4.1.311",
    "appel Db::add() dans la trace PHP",
])
def test_ce_qui_ressemble_seulement_a_une_adresse_n_est_pas_classe(texte):
    assert classer(texte).statut == "rien_trouve"


@pytest.mark.parametrize("texte", [
    "http://203.0.113.5/x", "GET /ban/203.0.113.5 HTTP/1.1", "src:203.0.113.5", "Vu depuis 203.0.113.5.",
    "203.0.113.5:443", "https://portail.example/H/203.0.113.5",
])
def test_une_vraie_adresse_reste_classee_quel_que_soit_ce_qui_l_entoure(texte):
    assert [a["adresse"] for a in classer(texte).donnees["adresses"]] == ["203.0.113.5"]


def test_une_adresse_ipv4_ecrite_en_hexadecimal_dans_une_ipv6_est_classee_par_elle():
    resultat = classer("depuis ::ffff:7f00:1")

    assert resultat.donnees["adresses"] == [{"adresse": "::ffff:7f00:1", "categorie": "bouclage (la machine elle-même)"}]


def test_sans_adresse_l_outil_n_a_rien_trouve():
    resultat = classer("Un e-mail bizarre, version 12.4 du logiciel")

    assert (resultat.statut, resultat.donnees) == ("rien_trouve", {})


def test_les_adresses_en_trop_sont_ecartees_entieres_et_comptees():
    resultat = classer("10.0.0.1 10.0.0.2 10.0.0.3 10.0.0.2", entrees_max=2)

    assert [a["adresse"] for a in resultat.donnees["adresses"]] == ["10.0.0.1", "10.0.0.2"]
    assert resultat.donnees["adresses_non_listees"] == 1
