"""Construction du graphe à partir de la config, du registre et des prompts."""

from collections.abc import Callable
from functools import partial

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from app.agents.registre import DefinitionAgent
from app.core.config import Config
from app.graph import noeuds
from app.graph.agent import EntreeAgent, creer_graphe_agent
from app.graph.appel import appeler
from app.graph.etat import Etat
from app.graph.prompts import Prompts
from app.security.masquage import Regles

FabriqueLLM = Callable[..., BaseChatModel]  # (temperature, modele=None) -> modèle


def construire_graphe(config: Config, registre: dict[str, DefinitionAgent], prompts: Prompts,
                      fabrique: FabriqueLLM, checkpointer: BaseCheckpointSaver | None = None):
    temperatures, tentatives = config.llm.temperatures, config.llm.tentatives_sortie
    regles = Regles(tuple(config.domaines_internes), tuple(config.motifs_secrets), config.masquage_actif)
    appel = partial(appeler, regles)
    graphe = StateGraph(Etat)

    graphe.add_node("routeur", noeuds.creer_routeur(
        fabrique(temperatures.routeur), prompts, registre, config.historique_routeur, tentatives, appel))
    graphe.add_node("reponse_directe", noeuds.creer_reponse_directe(
        fabrique(temperatures.agents), prompts, config.historique_routeur, appel))
    graphe.add_node("synthese", noeuds.creer_synthese(fabrique(temperatures.synthese), prompts, registre, appel))

    for agent in registre.values():
        llm = fabrique(agent.temperature if agent.temperature is not None else temperatures.agents, agent.modele)
        graphe.add_node(f"agent_{agent.nom}", creer_graphe_agent(agent, llm, prompts, tentatives, appel))
        graphe.add_edge(f"agent_{agent.nom}", "synthese")

    def aiguiller(etat: Etat):
        taches = etat["decision"]["taches"]
        if not taches:
            return "reponse_directe"
        demande = noeuds.demande_courante(etat)
        cle, table = etat["cle_masquage"], etat.get("correspondance", {})
        return [Send(f"agent_{t['agent']}", EntreeAgent(tache=t["tache"], demande=demande, cle_masquage=cle, correspondance=table))
                for t in taches]

    graphe.add_edge(START, "routeur")
    graphe.add_conditional_edges("routeur", aiguiller, ["reponse_directe", *(f"agent_{n}" for n in registre)])
    graphe.add_edge("reponse_directe", END)
    graphe.add_edge("synthese", END)
    return graphe.compile(checkpointer=checkpointer)
