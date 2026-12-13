"""Clarification : pauses, reprises, quota et information non fournie, avec un faux LLM."""

import pytest
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from app.graph.clarification import lire_reponses
from tests.faux import ANALYSE, INCIDENT, FauxLLM, besoin, config_de, contenus, enveloppe_de, envoyer

QUESTION_MAIL = "Quel est le contenu du message suspect ?"
QUESTION_LOG = "Pouvez-vous fournir un extrait du log ?"


def pauses(graphe, conversation="c1"):
    """Les interruptions en attente, par agent."""
    return {i.value["agent"]: i for i in graphe.get_state(config_de(conversation)).interrupts}


def deux_agents_en_pause(construire):
    faux = FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION_MAIL)], "reseau": [besoin(QUESTION_LOG)]})
    graphe = construire(faux)
    envoyer(graphe, INCIDENT)
    return faux, graphe


def test_deux_agents_en_pause_dans_la_meme_etape_sans_synthese(construire):
    faux, graphe = deux_agents_en_pause(construire)

    attentes = pauses(graphe)

    assert attentes["phishing"].value == {"agent": "phishing", "questions": [QUESTION_MAIL]}
    assert attentes["reseau"].value == {"agent": "reseau", "questions": [QUESTION_LOG]}
    assert attentes["phishing"].id != attentes["reseau"].id
    assert contenus(faux, "texte") == []


def reprendre(graphe, reponses_par_agent, conversation="c1"):
    attentes = pauses(graphe, conversation)
    reprise = {attentes[agent].id: reponses for agent, reponses in reponses_par_agent.items()}
    return graphe.invoke(Command(resume=reprise), config_de(conversation))


def test_a_la_reprise_chaque_agent_recoit_sa_reponse_puis_une_seule_synthese(construire):
    faux, graphe = deux_agents_en_pause(construire)

    etat = reprendre(graphe, {"phishing": ["Objet : urgent, lien joint"], "reseau": ["500 échecs en 2 minutes"]})

    premiere, seconde = faux.appels_d_analyse("phishing")
    assert "<precisions_analyste>" not in premiere
    precisions = seconde.split("<precisions_analyste>")[1].split("</precisions_analyste>")[0]
    assert QUESTION_MAIL in precisions and "Objet : urgent, lien joint" in precisions
    assert "500 échecs" not in seconde
    assert sorted(e["agent"] for e in etat["enveloppes"]) == ["phishing", "reseau"]
    assert len(contenus(faux, "texte")) == 1
    assert pauses(graphe) == {}


def test_information_non_fournie_gardee_et_signalee_meme_si_l_agent_l_oublie(construire):
    oubli = {"statut": "termine", "infos_manquantes": []}
    faux = FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION_MAIL), oubli], "reseau": [besoin(QUESTION_LOG)]})
    graphe = construire(faux)
    envoyer(graphe, INCIDENT)

    etat = reprendre(graphe, {"phishing": [""], "reseau": ["500 échecs en 2 minutes"]})

    assert "information non fournie" in faux.appels_d_analyse("phishing")[1]
    assert enveloppe_de(etat, "phishing")["infos_manquantes"] == [QUESTION_MAIL]
    assert enveloppe_de(etat, "reseau")["infos_manquantes"] == []
    avertissement, _, texte = etat["messages"][-1].content.partition("\n\n")
    assert avertissement.startswith("> ⚠️") and "phishing" in avertissement and QUESTION_MAIL in avertissement
    assert "reseau" not in avertissement
    assert texte.startswith("réponse ")


def test_une_analyse_complete_n_a_aucun_avertissement(construire):
    faux, graphe = deux_agents_en_pause(construire)

    etat = reprendre(graphe, {"phishing": ["Objet : urgent"], "reseau": ["500 échecs"]})

    assert etat["messages"][-1].content.startswith("réponse ")


def test_quota_epuise_le_code_conclut_sans_nouvelle_pause_ni_gravite_inventee(construire):
    faux = FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION_MAIL), besoin("Qui est le destinataire ?")],
                               "reseau": [besoin(QUESTION_LOG)]})
    graphe = construire(faux)
    envoyer(graphe, INCIDENT)

    etat = reprendre(graphe, {"phishing": ["Je ne sais pas trop"], "reseau": ["500 échecs"]})

    phishing = enveloppe_de(etat, "phishing")
    assert phishing["statut"] == "termine"
    assert phishing["gravite"] is None and phishing["confiance"] is None
    assert phishing["infos_manquantes"] == ["Qui est le destinataire ?"]
    assert pauses(graphe) == {}
    assert len(faux.appels_d_analyse("phishing")) == 2
    assert "gravité non évaluée" in etat["messages"][-1].content.partition("\n\n")[0]


def test_reprise_partielle_l_agent_servi_conclut_et_l_autre_pause_reste(construire):
    faux, graphe = deux_agents_en_pause(construire)
    identifiant_phishing = pauses(graphe)["phishing"].id

    reprendre(graphe, {"reseau": ["500 échecs en 2 minutes"]})

    assert list(pauses(graphe)) == ["phishing"]
    assert pauses(graphe)["phishing"].id == identifiant_phishing
    assert len(faux.appels_d_analyse("reseau")) == 2
    assert contenus(faux, "texte") == []

    etat = reprendre(graphe, {"phishing": []})

    assert pauses(graphe) == {}
    assert len(contenus(faux, "texte")) == 1
    assert enveloppe_de(etat, "reseau")["infos_manquantes"] == []


def test_le_quota_repart_de_zero_a_la_demande_suivante(construire):
    faux = FauxLLM([ANALYSE, ANALYSE], {"phishing": [besoin(QUESTION_MAIL), {}, besoin(QUESTION_MAIL)]})
    graphe = construire(faux)
    envoyer(graphe, "Mail bizarre")
    reprendre(graphe, {"phishing": ["Objet : urgent"]})

    envoyer(graphe, "Un autre mail bizarre")

    assert list(pauses(graphe)) == ["phishing"]


@pytest.mark.parametrize("quota", [0, 2])
def test_le_nombre_de_pauses_suit_max_clarifications(construire, registre_avec, quota):
    registre = registre_avec("phishing", max_clarifications=quota)
    faux = FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION_MAIL)] * (quota + 1)})
    graphe = construire(faux, registre=registre)
    envoyer(graphe, "Mail bizarre")

    nombre = 0
    while pauses(graphe):
        reprendre(graphe, {"phishing": ["je ne sais pas"]})
        nombre += 1

    assert nombre == quota
    assert faux.statuts_proposes("phishing") == [TOUS_LES_STATUTS] * quota + [SANS_BESOIN_INFOS]


def test_reprise_differee_depuis_sqlite_en_mode_strict_sans_refaire_l_analyse(construire, caplog):
    with SqliteSaver.from_conn_string(":memory:") as memoire:
        memoire.serde = JsonPlusSerializer(allowed_msgpack_modules=None)
        premier = FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION_MAIL)], "reseau": [besoin(QUESTION_LOG)]})
        envoyer(construire(premier, memoire), INCIDENT)

        plus_tard = FauxLLM([])
        graphe = construire(plus_tard, memoire)
        etat = reprendre(graphe, {"phishing": [""], "reseau": [""]})

    assert [n for n, _ in plus_tard.appels] == ["Enveloppe", "Enveloppe", "texte"]
    assert enveloppe_de(etat, "reseau")["infos_manquantes"] == [QUESTION_LOG]
    assert "Blocked deserialization" not in caplog.text


def test_une_question_sans_reponse_reste_signalee_meme_si_l_agent_en_garde_une_autre(construire):
    garde_q2 = {"statut": "termine", "infos_manquantes": ["Question 2 ?"]}
    faux = FauxLLM([ANALYSE], {"phishing": [besoin("Question 1 ?", "Question 2 ?"), garde_q2]})
    graphe = construire(faux)
    envoyer(graphe, "Mail bizarre")

    etat = reprendre(graphe, {"phishing": ["", ""]})

    assert sorted(enveloppe_de(etat, "phishing")["infos_manquantes"]) == ["Question 1 ?", "Question 2 ?"]


@pytest.mark.parametrize(("seconde_reponse", "manquantes"), [("Objet : urgent", []), ("", [QUESTION_MAIL])])
def test_quota_2_seule_la_derniere_reponse_a_une_question_compte(construire, registre_avec, seconde_reponse, manquantes):
    registre = registre_avec("phishing", max_clarifications=2)
    conclut = {"statut": "termine", "infos_manquantes": []}
    faux = FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION_MAIL), besoin(QUESTION_MAIL), conclut]})
    graphe = construire(faux, registre=registre)
    envoyer(graphe, "Mail bizarre")

    reprendre(graphe, {"phishing": [""]})
    etat = reprendre(graphe, {"phishing": [seconde_reponse]})

    assert enveloppe_de(etat, "phishing")["infos_manquantes"] == manquantes


@pytest.mark.parametrize(
    ("valeur", "reponses"),
    [(["a", " "], ["a", None]), ("a", ["a", None]), (None, [None, None]), ([], [None, None]),
     ([None, "b", "en trop"], [None, "b"]), ({"x": 1}, [None, None])],
)
def test_valeur_de_reprise_absente_ou_vide_vaut_information_non_fournie(valeur, reponses):
    assert [p["reponse"] for p in lire_reponses(["Q1", "Q2"], valeur)] == reponses


TOUS_LES_STATUTS = ["termine", "besoin_infos", "hors_perimetre"]
SANS_BESOIN_INFOS = ["termine", "hors_perimetre"]


def test_au_dernier_tour_le_llm_ne_peut_plus_demander_d_informations(construire):
    faux, graphe = deux_agents_en_pause(construire)

    reprendre(graphe, {"phishing": [""], "reseau": ["500 échecs"]})

    assert faux.statuts_proposes("phishing") == [TOUS_LES_STATUTS, SANS_BESOIN_INFOS]
    premiere, derniere = faux.consignes_d_analyse("phishing")
    assert "dernière analyse" not in premiere and "dernière analyse" in derniere


def test_sans_quota_la_premiere_analyse_est_deja_la_derniere(construire, registre_avec):
    registre = registre_avec("phishing", max_clarifications=0)
    faux = FauxLLM([ANALYSE])

    envoyer(construire(faux, registre=registre), "Mail bizarre")

    assert faux.statuts_proposes("phishing") == [SANS_BESOIN_INFOS]


def test_la_synthese_n_entend_parler_d_analyse_incomplete_que_si_c_est_vrai(construire, registre_avec):
    # Sinon le modèle annonce une analyse incomplète alors que rien ne manque (mesuré le 29/11 : 10 réponses sur 18).
    def consigne_de_synthese(faux, registre=None):
        envoyer(construire(faux, registre=registre), INCIDENT)
        (systeme,) = [messages[0].content for nom, messages in faux.appels if nom == "texte"]
        return systeme

    complete = consigne_de_synthese(FauxLLM([ANALYSE]))
    incomplete = consigne_de_synthese(FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION_MAIL)]}),
                                      registre_avec("phishing", max_clarifications=0))

    assert "incomplète" not in complete
    assert "incomplète" in incomplete
