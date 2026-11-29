"""Graphe de bout en bout avec un faux LLM : aucun appel réseau."""

import json

import pytest
from langchain_core.exceptions import ModelRateLimitError
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from app.graph.prompts import baliser, historique
from tests.faux import ANALYSE, SALUTATION, FauxLLM, config_de, contenus, envoyer


def test_salutation_en_reponse_directe(construire):
    faux = FauxLLM([SALUTATION])

    etat = envoyer(construire(faux), "Bonjour")

    assert etat["enveloppes"] == []
    assert [n for n, _ in faux.appels] == ["Decision", "texte"]
    assert baliser(type_demande="salutation") in contenus(faux, "texte")[0]


def test_analyse_parallele_puis_synthese(construire):
    faux = FauxLLM([ANALYSE])

    etat = envoyer(construire(faux), "Mail douteux et 500 échecs SSH")

    assert sorted(e["agent"] for e in etat["enveloppes"]) == ["phishing", "reseau"]
    assert all("<demande_analyste>\nMail douteux" in c for c in contenus(faux, "Enveloppe"))
    assert "T1684.001 : Social Engineering: Impersonation" in faux.consignes_d_analyse("phishing")[0]
    synthese = contenus(faux, "texte")
    assert len(synthese) == 1 and '"agent": "phishing"' in synthese[0] and '"agent": "reseau"' in synthese[0]
    assert etat["messages"][-1].content == "réponse 4"


def test_les_enveloppes_repartent_de_zero_a_chaque_demande(construire):
    graphe = construire(FauxLLM([ANALYSE, SALUTATION]))

    envoyer(graphe, "Mail douteux et 500 échecs SSH")
    etat = envoyer(graphe, "Merci")

    assert etat["enveloppes"] == []
    assert len(etat["messages"]) == 4


def test_le_routeur_voit_l_historique_de_la_conversation(construire):
    faux = FauxLLM([SALUTATION, SALUTATION])
    graphe = construire(faux)

    envoyer(graphe, "Bonjour")
    envoyer(graphe, "Re-bonjour")

    assert "Analyste : Bonjour\nAssistant : réponse 2" in contenus(faux, "Decision")[1]


def test_sortie_refusee_relancee(construire):
    faux = FauxLLM([SALUTATION], echecs_routeur=1)

    envoyer(construire(faux), "Bonjour")

    assert [n for n, _ in faux.appels] == ["Decision", "Decision", "texte"]


def test_historique_limite_aux_derniers_messages():
    messages = [HumanMessage("h1"), AIMessage("a1"), HumanMessage("h2"), AIMessage("a2"), HumanMessage("h3")]

    assert historique(messages, 2) == "Analyste : h2\nAssistant : a2"
    assert historique(messages, 12).startswith("Analyste : h1")
    assert historique(messages, 0) == ""


def test_la_memoire_se_relit_en_mode_strict(construire, caplog):
    # Mode strict de LangGraph : seuls les types sûrs sont relus depuis un point de sauvegarde.
    memoire = InMemorySaver(serde=JsonPlusSerializer(allowed_msgpack_modules=None))
    graphe = construire(FauxLLM([ANALYSE]), memoire)

    envoyer(graphe, "Mail douteux et 500 échecs SSH")
    list(memoire.list(config_de()))

    assert "Blocked deserialization" not in caplog.text


def quota_epuise(_=None):
    raise ModelRateLimitError("429")


@pytest.mark.parametrize("faux, appel", [
    (lambda: FauxLLM([quota_epuise, SALUTATION]), "Decision"),
    (lambda: FauxLLM([ANALYSE], {"phishing": [quota_epuise]}), "Enveloppe"),
])
def test_une_erreur_du_fournisseur_n_est_tentee_qu_une_fois_par_le_graphe(construire, faux, appel):
    # Les nouvelles tentatives appartiennent au client du fournisseur : en ajouter multiplierait les 429.
    faux = faux()
    graphe = construire(faux)

    with pytest.raises(ModelRateLimitError):
        envoyer(graphe, "Mail bizarre")

    noms = [nom for nom, _ in faux.appels]
    assert (noms.count(appel) if appel == "Decision" else len(faux.appels_d_analyse("phishing"))) == 1


def test_une_reponse_illisible_du_fournisseur_n_est_pas_traitee_comme_une_sortie_refusee(construire):
    def illisible(_):
        raise json.JSONDecodeError("réponse illisible", "<html>", 0)

    faux = FauxLLM([ANALYSE], {"phishing": [illisible]})

    with pytest.raises(json.JSONDecodeError):
        envoyer(construire(faux), "Mail bizarre")

    assert len(faux.appels_d_analyse("phishing")) == 1
