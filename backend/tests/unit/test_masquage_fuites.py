"""Fuites trouvées à la revue du 28/11, une par une. Toutes les valeurs sont fictives."""

import base64
import time

import pytest

from app.security.masquage import masquer, masquer_structure, restaurer
from tests.unit.test_masquage import CLE, REGLES, regles_reelles

IP = "203.0.113.45"
URL = "https://intranet.entreprise.example"


@pytest.mark.parametrize(
    ("texte", "secrets"),
    [
        # Le chemin HTTP protégé ne doit couvrir que la cible, pas la suite de la ligne.
        (f"Requête GET /login depuis {IP} en HTTP/1.1", [IP]),
        (f"2026-11-28 GET /default.aspx - 443 - {IP} HTTP/1.1 200", [IP]),
        (f'{{"request":"GET /login","src_ip":"{IP}","user":"alice@entreprise.example"}}', [IP, "alice@"]),
        # tcpdump colle le port à l'adresse.
        (f"IP {IP}.52144 > 10.0.0.6.22: Flags [S]", [IP, "10.0.0.6"]),
        # IPv6 précédée d'un libellé ou suivie de deux-points.
        ("IP:2001:db8::1 refusée", ["2001:db8::1"]),
        ("from 2001:db8::42: port 22", ["2001:db8::42"]),
        # URL internes collées à d'autres caractères, ou imbriquées dans une URL externe.
        (f"url={URL},status=200", ["intranet.entreprise"]),
        (f"{URL}|200", ["intranet.entreprise"]),
        (f"[{URL}](https://evil.example)", ["intranet.entreprise"]),
        (f'{{"msg":"vu {URL}\\nfin"}}', ["intranet.entreprise"]),
        (f"https://paypa1.com/r?u={URL}/projet", ["intranet.entreprise"]),
        ("rené@entreprise.example et jérôme@entreprise.example", ["rené", "jérô"]),
        # Secrets masqués seulement en partie.
        ("token=eyJhbGciOiJSU0EifQ.aaaaaaaaaa.bbbbbbbbbb.cccccccccc.dddddddddd", ["cccccccccc", "dddddddddd"]),
        ("password=AKIAABCDEFGHIJKLMNOPresteSecret99", ["resteSecret99"]),
        ("token: Bearer abcdef123456", ["abcdef123456"]),
        ("password=Abcd;efgh12 fin", ["efgh12"]),
        ('{"password": "p@ss w0rd!"}', ["p@ss", "w0rd"]),
        ('password="ma phrase secrète"', ["phrase secrète"]),
    ],
)
def test_aucun_morceau_sensible_ne_reste_visible(texte, secrets):
    resultat, table = masquer(texte, CLE, regles_reelles())

    assert [s for s in secrets if s in resultat] == []
    assert restaurer(resultat, table) == texte


def test_structure_masquee_avant_serialisation_meme_apres_un_saut_de_ligne_ou_une_barre_oblique():
    blocs = {"enveloppes": [{"constats": ["Mot utilisé :\nAb\\cd1234", "Compte :\nalice@entreprise.example"]}],
             "demande": "password=Ab\\cd1234"}

    masques, table = masquer_structure(blocs, CLE, regles_reelles())

    assert "cd1234" not in str(masques) and "alice" not in str(masques)
    assert sorted(table.values()) == ["Ab\\cd1234", "alice@entreprise.example"]
    assert restaurer(masques, table) == blocs


def test_un_secret_appris_dans_un_bloc_est_masque_dans_ceux_qui_le_precedent():
    masques, _ = masquer_structure(["Le mot Abc123! est faible.", "password=Abc123!"], CLE, regles_reelles())

    assert "Abc123!" not in str(masques)


def test_restauration_de_chevrons_echappes_en_markdown():
    _, table = masquer(IP, CLE, REGLES)
    nu = next(iter(table)).strip("<>")

    assert restaurer(f"bloquer \\<{nu}\\> vite", table) == f"bloquer {IP} vite"


@pytest.mark.parametrize("motif", ["QUJDREVGR0g", "a.", "ab:", "x" * 40 + ":a:b "])
def test_une_longue_chaine_collee_ne_bloque_pas_le_masquage(motif):
    # Une pièce jointe encodée dans un e-mail : le temps doit rester proportionnel à la taille.
    texte = (motif * 100_000)[:100_000]
    debut = time.perf_counter()

    masquer(texte, CLE, regles_reelles())

    assert time.perf_counter() - debut < 2


@pytest.mark.parametrize("echappement", ["n", "t", "r"])
@pytest.mark.parametrize("adresse", ["2001:db8::1", "2a01:e0a:1::5", "fe80::1"])
def test_ipv6_apres_un_echappement_ecrit_en_toutes_lettres(echappement, adresse):
    resultat, table = masquer(f"x\\{echappement}{adresse} fin", CLE, regles_reelles())

    assert list(table.values()) == [adresse]
    assert resultat.startswith(f"x\\{echappement}<IP_")


def test_un_long_journal_a_nombreuses_adresses_reste_rapide_meme_avec_la_memoire():
    journal = "\n".join(f"Failed password for u{i} from 10.{i // 250}.{i % 250}.7 port {1000 + i}" for i in range(2000))
    _, table = masquer(journal, CLE, regles_reelles())
    debut = time.perf_counter()

    masques, _ = masquer_structure({"demande_analyste": journal}, CLE, regles_reelles(), table)

    assert time.perf_counter() - debut < 5
    assert len(table) == 2000 and "10.0.0.7" not in masques["demande_analyste"]


# --- Seconde revue, défaut 1 : un secret suivi de « , » ou « ; ».
@pytest.mark.parametrize("separateur", [",", ";"])
def test_le_debut_d_un_secret_suivi_d_un_separateur_reste_masque_une_fois_reformule(separateur):
    ligne = f"password=Abc123!{separateur}user=bob"
    masque_, table = masquer(ligne, CLE, regles_reelles())

    ensuite, _ = masquer("Le mot Abc123! est faible.", CLE, regles_reelles(), table)

    assert "Abc123!" not in masque_ and "Abc123!" not in ensuite
    assert restaurer(masque_, table) == ligne


def test_dans_un_chemin_un_secret_s_arrete_au_separateur_et_la_charge_reste_visible():
    ligne = "GET /dl?token=abcd1234;cat+/etc/passwd HTTP/1.1"

    resultat, _ = masquer(ligne, CLE, regles_reelles())

    assert "abcd1234" not in resultat and ";cat+/etc/passwd HTTP/1.1" in resultat


# --- Défaut 2 : une injection SQL ou une commande n'est pas un secret entre guillemets.
@pytest.mark.parametrize(
    "ligne",
    [
        "GET /login?user=admin&password=' OR '1'='1 HTTP/1.1",
        'grep "password=" /var/log/auth.log | grep "sshd"',
    ],
)
def test_une_charge_apres_un_guillemet_reste_visible_et_n_est_pas_memorisee(ligne):
    assert masquer(ligne, CLE, regles_reelles()) == (ligne, {})


# --- Défaut 3 : une URL interne est masquée jusqu'au bout.
@pytest.mark.parametrize(
    ("url", "secrets"),
    [
        (f"{URL}/s?filter[user]=jdupont", ["jdupont"]),
        (f"{URL}/x?password=Zq7[Kp93secret", ["Kp93secret"]),
        ("https://admin:Secret2026|@intranet.entreprise.example/x", ["Secret2026", "intranet.entreprise"]),
        (f"{URL}/a|b/projet", ["projet"]),
    ],
)
def test_une_url_interne_avec_crochets_ou_barre_verticale_est_masquee_jusqu_au_bout(url, secrets):
    resultat, table = masquer(f"vu {url} ensuite", CLE, regles_reelles())

    assert [s for s in secrets if s in resultat] == [] and resultat.endswith(" ensuite")
    assert restaurer(resultat, table) == f"vu {url} ensuite"


def test_un_lien_markdown_garde_l_url_externe_visible():
    resultat = masquer(f"[{URL}](https://evil.example/p)", CLE, regles_reelles())[0]

    assert "intranet" not in resultat and "(https://evil.example/p)" in resultat


# --- Défaut 4 : chaînes qui prenaient plusieurs secondes.
@pytest.mark.parametrize(
    "motif",
    [base64.b64encode(b'{"a":1}' * 21).decode(),  # sans « = » : une seule longue chaîne
     "http://a,", "-----BEGIN RSA PRIVATE KEY-----\n", "password=",
     f"{URL},"],
)
def test_les_chaines_signalees_a_la_seconde_revue_restent_rapides(motif):
    texte = (motif * 100_000)[:100_000]
    debut = time.perf_counter()

    masquer(texte, CLE, regles_reelles())

    assert time.perf_counter() - debut < 2


@pytest.mark.parametrize("secret", ["Ab;cdefgh12", "x,Motdepasse9"])
def test_dans_un_chemin_un_secret_au_debut_trop_court_est_masque_en_entier(secret):
    resultat, _ = masquer(f"GET /x?password={secret} HTTP/1.1", CLE, regles_reelles())

    assert secret not in resultat and resultat.endswith(" HTTP/1.1")
