"""Construction du graphe à partir de la config, du registre et des prompts."""

from collections.abc import Callable

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from app.agents.registre import DefinitionAgent
from app.core.config import Config
from app.graph import noeuds
from app.graph.etat import Etat
from app.graph.prompts import Prompts

FabriqueLLM = Callable[..., BaseChatModel]  # (temperature, modele=None) -> modèle


def construire_graphe(config: Config, registre: dict[str, DefinitionAgent], prompts: Prompts,
                      fabrique: FabriqueLLM, checkpointer: BaseCheckpointSaver | None = None):
    temperatures, tentatives = config.llm.temperatures, config.llm.tentatives_sortie
    graphe = StateGraph(Etat)

    graphe.add_node("routeur", noeuds.creer_routeur(
        fabrique(temperatures.routeur), prompts, registre, config.historique_routeur, tentatives))
    graphe.add_node("reponse_directe", noeuds.creer_reponse_directe(
        fabrique(temperatures.agents), prompts, config.historique_routeur))
    graphe.add_node("synthese", noeuds.creer_synthese(fabrique(temperatures.synthese), prompts))

    for agent in registre.values():
        llm = fabrique(agent.temperature if agent.temperature is not None else temperatures.agents, agent.modele)
        graphe.add_node(f"analyse_{agent.nom}", noeuds.creer_analyse(agent, llm, prompts, tentatives),
                        input_schema=noeuds.EntreeAgent)
        graphe.add_edge(f"analyse_{agent.nom}", "synthese")

    def aiguiller(etat: Etat):
        taches = etat["decision"]["taches"]
        if not taches:
            return "reponse_directe"
        demande = noeuds.demande_courante(etat)
        return [Send(f"analyse_{t['agent']}", noeuds.EntreeAgent(tache=t["tache"], demande=demande))
                for t in taches]

    graphe.add_edge(START, "routeur")
    graphe.add_conditional_edges("routeur", aiguiller, ["reponse_directe", *(f"analyse_{n}" for n in registre)])
    graphe.add_edge("reponse_directe", END)
    graphe.add_edge("synthese", END)
    return graphe.compile(checkpointer=checkpointer)
