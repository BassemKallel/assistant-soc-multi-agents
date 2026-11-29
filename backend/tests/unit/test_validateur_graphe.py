"""Liste blanche MITRE dans le graphe, avec un faux LLM."""

import pytest

from tests.faux import ANALYSE, INCIDENT, SALUTATION, FauxLLM, besoin, enveloppe_de, envoyer

RETIREE = "[référence retirée]"
# T1566 : phishing seul. T1046 : reseau seul. CWE-307 : reseau, jamais phishing.
CITEES = ["T1566", "T1046", "CWE-307"]


def test_chaque_enveloppe_est_filtree_selon_les_listes_de_son_agent(construire):
    citation = {"references": CITEES, "constats": ["Indices de T1046"]}
    faux = FauxLLM([ANALYSE], {"phishing": [citation], "reseau": [citation]})

    etat = envoyer(construire(faux), INCIDENT)

    assert enveloppe_de(etat, "phishing")["references"] == ["T1566"]
    assert enveloppe_de(etat, "phishing")["constats"] == [f"Indices de {RETIREE}"]
    assert enveloppe_de(etat, "reseau")["references"] == ["T1046", "CWE-307"]
    assert enveloppe_de(etat, "reseau")["constats"] == ["Indices de T1046"]


def test_la_question_affichee_a_l_analyste_est_filtree(construire):
    faux = FauxLLM([ANALYSE], {"phishing": [besoin("Le mail évoque-t-il T9999 ?")]})

    etat = envoyer(construire(faux), INCIDENT)

    (pause,) = etat["__interrupt__"]
    assert pause.value["questions"] == [f"Le mail évoque-t-il {RETIREE} ?"]


def test_une_conclusion_ecrite_par_le_code_est_filtree(construire, registre_avec):
    registre = registre_avec("phishing", max_clarifications=0)
    faux = FauxLLM([ANALYSE], {"phishing": [besoin("Le mail évoque-t-il T9999 ?")]})

    etat = envoyer(construire(faux, registre=registre), INCIDENT)

    assert enveloppe_de(etat, "phishing")["infos_manquantes"] == [f"Le mail évoque-t-il {RETIREE} ?"]


DEMANDE = "Que penser de T1046, T1566 et T9999 ?"
RESEAU_SEUL = {"type_demande": "analyse", "taches": [{"agent": "reseau", "tache": "Analyser le log SSH"}]}


@pytest.mark.parametrize("decision, attendu", [
    (RESEAU_SEUL, f"Que penser de T1046, {RETIREE} et {RETIREE} ?"),
    (ANALYSE, f"Que penser de T1046, T1566 et {RETIREE} ?"),
])
def test_la_synthese_ne_cite_que_les_listes_des_agents_sollicites(construire, decision, attendu):
    # Le faux LLM répète son message : la réponse reprend les identifiants de la demande.
    faux = FauxLLM([decision], echo=True)

    etat = envoyer(construire(faux), DEMANDE)

    assert attendu in etat["messages"][-1].text
    assert "T9999" not in etat["messages"][-1].text


def test_la_reponse_directe_reste_intacte(construire):
    faux = FauxLLM([SALUTATION], echo=True)

    etat = envoyer(construire(faux), DEMANDE)

    assert DEMANDE in etat["messages"][-1].text
