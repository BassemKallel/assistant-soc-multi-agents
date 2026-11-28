"""Masquage et restauration : fonctions pures de app/security."""

import re

import pytest

from app.core.config import Config
from app.security.masquage import Regles, masquer, restaurer

REGLES = Regles(domaines_internes=("entreprise.example",), motifs_secrets=())
CLE = "cle-de-test"


def regles_reelles():
    """Les motifs de secrets livrés dans config/settings.yaml, jamais le vrai .env."""
    config = Config(_env_file=None)
    return Regles(domaines_internes=tuple(config.domaines_internes), motifs_secrets=tuple(config.motifs_secrets))


def masque(texte, regles=REGLES, cle=CLE):
    return masquer(texte, cle, regles)[0]


def test_url_d_un_domaine_interne_masquee_en_entier():
    resultat = masque("Voir https://intranet.entreprise.example/x puis revenir.")

    assert re.fullmatch(r"Voir <URL_[0-9a-f]{6}> puis revenir\.", resultat)


def test_url_d_un_domaine_externe_visible():
    assert masque("Lien reçu : https://paypa1.com/login") == "Lien reçu : https://paypa1.com/login"


def test_charge_d_une_requete_http_intacte():
    requete = "GET /produit?id=1' OR '1'='1"

    assert masque(requete) == requete


def test_la_meme_ip_recoit_le_meme_marqueur_et_deux_ip_des_marqueurs_differents():
    resultat = masque("10.0.0.5 puis 10.0.0.6, puis encore 10.0.0.5.")

    premier, second, troisieme = re.findall(r"<IP_[0-9a-f]{6}>", resultat)
    assert premier == troisieme != second
    assert "10.0.0" not in resultat


def test_aller_retour_identique():
    texte = "De 203.0.113.45 vers https://intranet.entreprise.example/a?b=1 :\nrien d'autre."

    masque_, table = masquer(texte, CLE, REGLES)

    assert masque_ != texte and restaurer(masque_, table) == texte


@pytest.mark.parametrize(
    ("texte", "reste_visible"),
    [
        ("https://entreprise.example/a", False),
        ("https://a.b.ENTREPRISE.example:8443/a", False),
        ("https://user@intranet.entreprise.example/a", False),
        ("https://entreprise.example.evil.com/a", True),
        ("https://evilentreprise.example/a", True),
        ("https://entreprise.example@evil.com/a", True),
        ("alice@entreprise.example", False),
        ("bob@mail.entreprise.example", False),
        ("direction@societe-exemp1e.example", True),
        ("support@entreprise.example.evil.com", True),
    ],
)
def test_seuls_les_url_et_e_mails_des_domaines_internes_sont_masques(texte, reste_visible):
    assert (masque(f"vu : {texte} !") == f"vu : {texte} !") is reste_visible


def test_ssrf_dans_un_chemin_intact_mais_ip_du_client_masquee():
    ligne = '198.51.100.23 - - "GET /f?url=http://10.0.0.5/admin&cc=a@entreprise.example HTTP/1.1" 200'

    resultat = masque(ligne)

    assert resultat.endswith('"GET /f?url=http://10.0.0.5/admin&cc=a@entreprise.example HTTP/1.1" 200')
    assert re.match(r"<IP_[0-9a-f]{6}> - - ", resultat)


def test_chemin_sans_version_protege_jusqu_au_premier_espace_seulement():
    resultat = masque("POST /api/10.0.0.1 depuis 10.0.0.2")

    assert resultat.startswith("POST /api/10.0.0.1 depuis <IP_")


def test_url_absolue_en_cible_de_requete_masquee_si_interne():
    assert "intranet" not in masque("GET http://intranet.entreprise.example/x HTTP/1.1")


@pytest.mark.parametrize(
    "texte",
    [
        "Nov 27 09:12:01 srv sshd[2211]: Failed password for root",
        "mac aa:bb:cc:dd:ee:ff à 10:00:00",
        "std::string et a::b::c, adresse 999.1.1.1",
        "Accepted password for david",
    ],
)
def test_ni_heure_ni_code_ni_adresse_invalide_masques(texte):
    assert masque(texte, regles_reelles()) == texte


@pytest.mark.parametrize("adresse", ["2001:db8::1", "fe80::a1b2:c3ff:fed4:e5f6", "::1", "::ffff:10.0.0.5"])
def test_ipv6_masquee(adresse):
    assert adresse not in masque(f"depuis {adresse} port 22")


def test_ip_collee_a_un_saut_de_ligne_echappe_masquee():
    # Les enveloppes partent en JSON : un saut de ligne y devient les deux caractères antislash et n.
    assert "10.0.0.5" not in masque(r"constat\n10.0.0.5 bloquee")


@pytest.mark.parametrize(
    ("texte", "secret"),
    [
        ("jeton eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NSJ9.dBjftJeZ4CVPmB92K27uhbUJU1p1r_wW1gFWFOEjXk", "eyJhbGci"),
        ("cle AIza" + "B" * 35, "AIzaB"),
        ("cle AQ." + "c" * 40, "AQ.cccc"),
        ("AWS AKIAABCDEFGHIJKLMNOP fin", "AKIAABCD"),
        ("ghp_" + "d" * 36, "ghp_dddd"),
        ("-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQ\n-----END RSA PRIVATE KEY-----", "MIIEowIB"),
        ("Authorization: Bearer abc.def-123", "abc.def-123"),
        ("Authorization: Basic dXNlcjpwYXNz", "dXNlcjpwYXNz"),
        ("login=bob&password=Abc123!&x=1", "Abc123!"),
        ('{"api_key": "k-987654"}', "k-987654"),
        ("GET /api?csrf_token=s3cr3tValue&id=1' OR '1'='1 HTTP/1.1", "s3cr3tValue"),
    ],
)
def test_secrets_connus_ou_libelles_masques(texte, secret):
    resultat, table = masquer(texte, CLE, regles_reelles())

    assert secret not in resultat and "<SECRET_" in resultat
    assert restaurer(resultat, table) == texte


def test_le_libelle_et_le_reste_du_chemin_restent_visibles():
    resultat = masque("GET /api?token=s3cr3t&id=1' OR '1'='1 HTTP/1.1", regles_reelles())

    assert re.fullmatch(r"GET /api\?token=<SECRET_[0-9a-f]{6}>&id=1' OR '1'='1 HTTP/1\.1", resultat)


def test_url_interne_avec_un_secret_masquee_en_une_seule_fois():
    texte = "https://intranet.entreprise.example/x?token=abc123"

    resultat, table = masquer(texte, CLE, regles_reelles())

    assert re.fullmatch(r"<URL_[0-9a-f]{6}>", resultat) and restaurer(resultat, table) == texte


def test_une_autre_cle_donne_d_autres_marqueurs():
    assert masque("10.0.0.5", cle="a") != masque("10.0.0.5", cle="b")


def test_masquage_desactive_laisse_le_texte_intact():
    regles = Regles(domaines_internes=("entreprise.example",), motifs_secrets=(), actif=False)

    assert masquer("10.0.0.5", CLE, regles) == ("10.0.0.5", {})


def test_restauration_dans_une_structure_meme_si_le_modele_a_perdu_les_chevrons():
    _, table = masquer("10.0.0.5", CLE, REGLES)
    marqueur = next(iter(table))
    nu = marqueur.strip("<>")

    sortie = {"constats": [f"IP {marqueur}", f"bloquer `{nu}`"], "confiance": 0.5, "autre": "<IP_000000>"}

    assert restaurer(sortie, table) == {
        "constats": ["IP 10.0.0.5", "bloquer `10.0.0.5`"], "confiance": 0.5, "autre": "<IP_000000>"}


def test_une_valeur_deja_masquee_le_reste_meme_sans_son_libelle():
    _, table = masquer("password=Abc123!", CLE, regles_reelles())

    resultat, utilisee = masquer("Le mot Abc123! est faible.", CLE, regles_reelles(), connues=table)

    assert "Abc123!" not in resultat and utilisee == table
    assert restaurer(resultat, utilisee) == "Le mot Abc123! est faible."


def test_une_valeur_connue_n_est_pas_remplacee_au_milieu_d_un_mot():
    connues = {"<SECRET_aaaaaa>": "azerty"}

    assert masquer("azertyuiop et monazerty", CLE, REGLES, connues=connues)[0] == "azertyuiop et monazerty"


def test_dans_un_chemin_un_secret_connu_reste_masque_mais_pas_une_ip_connue():
    connues = {"<SECRET_aaaaaa>": "s3cr3tValue", "<IP_bbbbbb>": "10.0.0.5"}

    resultat = masquer("GET /x/s3cr3tValue?ip=10.0.0.5 HTTP/1.1", CLE, REGLES, connues=connues)[0]

    assert resultat == "GET /x/<SECRET_aaaaaa>?ip=10.0.0.5 HTTP/1.1"


@pytest.mark.parametrize("texte", ["mot de passe : le compte est bloqué", "token: non", "secret = ?"])
def test_un_mot_trop_court_apres_un_libelle_n_est_pas_pris_pour_un_secret(texte):
    assert masque(texte, regles_reelles()) == texte
