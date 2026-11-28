"""Liste blanche MITRE : seuls les identifiants des listes de l'agent sortent du graphe."""

import pytest

from app.schemas.enveloppe import Enveloppe
from app.security.validateur_mitre import filtrer_references, filtrer_texte, valider_enveloppe

AUTORISES = frozenset({"T1110", "T1110.001", "CWE-307", "CWE-89"})


def test_un_identifiant_autorise_est_garde():
    assert filtrer_references(["T1110", "CWE-307"], AUTORISES) == ["T1110", "CWE-307"]


def test_un_identifiant_invente_est_retire():
    assert filtrer_references(["T1110", "T9999", "CWE-9999"], AUTORISES) == ["T1110"]


def test_une_liste_cwe_vide_retire_toute_cwe():
    assert filtrer_references(["T1566", "CWE-89"], frozenset({"T1566"})) == ["T1566"]


@pytest.mark.parametrize("ecrites, attendues", [
    (["MITRE ATT&CK T1110 - Brute Force"], ["T1110"]),
    (["cwe-307", "t1110.001"], ["CWE-307", "T1110.001"]),
    (["T1110, CWE-307 et T9999"], ["T1110", "CWE-307"]),
    (["T1110", "T1110 - Brute Force"], ["T1110"]),
    (["CWE 89"], ["CWE-89"]),
    (["CWE\u00a089", "CWE\u2011307", "CWE\u201389"], ["CWE-89", "CWE-307"]),
    (["RFC 7457", "OWASP A03"], []),
    (["T1110.003"], []),  # sous-technique absente, même si la technique mère est autorisée
    (["https://attack.mitre.org/techniques/T1110/002/"], []),  # même règle écrite en URL
    (["attack.mitre.org/techniques/T1110/001/"], ["T1110.001"]),
])
def test_les_identifiants_sont_extraits_puis_filtres(ecrites, attendues):
    assert filtrer_references(ecrites, AUTORISES) == attendues


@pytest.mark.parametrize("texte, attendu", [
    ("Brute force (T1110), voir CWE-307.", "Brute force (T1110), voir CWE-307."),
    ("Technique T9999, puis CWE-9999.", "Technique [retirée], puis [retirée]."),
    ("T1110.003 observée", "[retirée] observée"),  # jamais « sauvée » par sa technique mère
    ("**t9999** et cwe 9999 ; _T9999_", "**[retirée]** et [retirée] ; _[retirée]_"),
    ("APT1234, T1234abcd, 2026-11-28T10:15:30, 20261128T101530",
     "APT1234, T1234abcd, 2026-11-28T10:15:30, 20261128T101530"),
    ("cwe 307 reste écrit tel quel", "cwe 307 reste écrit tel quel"),
    ("Voir /techniques/T1110/002/ et /T1110/001/", "Voir /techniques/[retirée]/ et /T1110/001/"),
    ("T1110/2024, T1110/T9999", "T1110/2024, T1110/[retirée]"),
    ("Top 25 CWE\n1. Bloquer la source", "Top 25 CWE\n1. Bloquer la source"),  # jamais d'une ligne à l'autre
])
def test_dans_un_texte_seuls_les_identifiants_interdits_sont_remplaces(texte, attendu):
    assert filtrer_texte(texte, AUTORISES, "[retirée]") == attendu


def test_tout_le_texte_d_une_enveloppe_est_filtre():
    enveloppe = Enveloppe(
        agent="reseau", statut="termine", gravite="elevee", confiance=0.8,
        constats=["Brute force T1110, pas T9999"], recommandations=["Corriger CWE-9999 et CWE-307"],
        references=["T1110 - Brute Force", "T9999"], infos_manquantes=["Le port visé par T9999 ?"])

    filtree = valider_enveloppe(enveloppe, AUTORISES, "[retirée]")

    assert filtree == Enveloppe(
        agent="reseau", statut="termine", gravite="elevee", confiance=0.8,
        constats=["Brute force T1110, pas [retirée]"], recommandations=["Corriger [retirée] et CWE-307"],
        references=["T1110"], infos_manquantes=["Le port visé par [retirée] ?"])
    # Une question filtrée revient au dernier tour, recopiée mot pour mot.
    assert valider_enveloppe(filtree, AUTORISES, "[retirée]") == filtree


def test_deux_questions_rendues_identiques_n_en_font_qu_une():
    # Sinon la réponse à la seconde effacerait la première, restée sans réponse.
    enveloppe = Enveloppe(agent="reseau", statut="besoin_infos", infos_manquantes=["Vu T9998 ?", "Vu T9999 ?"])

    assert valider_enveloppe(enveloppe, AUTORISES, "[retirée]").infos_manquantes == ["Vu [retirée] ?"]
