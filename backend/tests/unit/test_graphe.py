"""Graphe de bout en bout avec un faux LLM : aucun appel réseau."""

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableLambda
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from app.agents.registre import charger_registre
from app.core.fichiers import lire_yaml
from app.graph.construction import construire_graphe
from app.graph.prompts import Prompts, baliser, historique
from app.schemas.routage import DecisionRoutage

SALUTATION = {"type_demande": "salutation", "taches": []}
ANALYSE = {"type_demande": "analyse", "taches": [
    {"agent": "phishing", "tache": "Analyser l'e-mail"},
    {"agent": "reseau", "tache": "Analyser le log SSH"},
]}
ENVELOPPE = {"agent": "nom-invente", "statut": "termine", "gravite": "elevee", "confiance": 0.8}


class FauxLLM:
    """Rend les décisions dans l'ordre, une enveloppe fixe, et note chaque appel."""

    def __init__(self, decisions, echecs_routeur=0):
        self.decisions, self.echecs_routeur, self.appels = list(decisions), echecs_routeur, []

    def with_structured_output(self, schema):
        def repondre(messages):
            self.appels.append((schema.__name__, messages))
            if issubclass(schema, DecisionRoutage):
                if self.echecs_routeur:
                    self.echecs_routeur -= 1
                    raise ValueError("sortie refusée")
                return schema.model_validate(self.decisions.pop(0))
            return schema.model_validate(ENVELOPPE)

        return RunnableLambda(repondre)

    def invoke(self, messages):
        self.appels.append(("texte", messages))
        return AIMessage(f"réponse {len(self.appels)}")


@pytest.fixture
def construire(charger_config):
    config = charger_config()
    registre = charger_registre(config.dossier_agents)
    prompts = lire_yaml(config.fichier_orchestrateur, Prompts)

    def construire_avec(faux, memoire=None):
        return construire_graphe(config, registre, prompts, lambda *a, **k: faux, memoire or InMemorySaver())

    return construire_avec


def envoyer(graphe, demande, conversation="c1"):
    return graphe.invoke({"messages": [HumanMessage(demande)]}, {"configurable": {"thread_id": conversation}})


def contenus(faux, nom):
    return [messages[-1].content for n, messages in faux.appels if n == nom]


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
    systemes_agents = [m[0].content for n, m in faux.appels if n == "Enveloppe"]
    assert any("T1684.001 : Social Engineering: Impersonation" in s for s in systemes_agents)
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


def test_historique_limite_aux_derniers_echanges():
    messages = [HumanMessage("h1"), AIMessage("a1"), HumanMessage("h2"), AIMessage("a2"), HumanMessage("h3")]

    assert historique(messages, 1) == "Analyste : h2\nAssistant : a2"
    assert historique(messages, 6).startswith("Analyste : h1")
    assert historique(messages, 0) == ""


def test_la_memoire_se_relit_en_mode_strict(construire, caplog):
    # Mode strict de LangGraph : seuls les types sûrs sont relus depuis un point de sauvegarde.
    memoire = InMemorySaver(serde=JsonPlusSerializer(allowed_msgpack_modules=None))
    graphe = construire(FauxLLM([ANALYSE]), memoire)

    envoyer(graphe, "Mail douteux et 500 échecs SSH")
    list(memoire.list({"configurable": {"thread_id": "c1"}}))

    assert "Blocked deserialization" not in caplog.text
