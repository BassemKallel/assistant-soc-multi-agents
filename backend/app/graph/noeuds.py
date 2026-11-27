"""Nœuds du graphe. Chacun reçoit son LLM en paramètre, ce qui le rend testable avec un faux."""

import json
from typing import TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.agents.registre import DefinitionAgent
from app.graph.etat import Etat
from app.graph.prompts import Prompts, baliser, consignes, historique, presenter_agents
from app.schemas.enveloppe import Enveloppe
from app.schemas.routage import schema_decision


class EntreeAgent(TypedDict):
    # Un dictionnaire : LangGraph l'enregistre dans SQLite et le relit même en mode strict.
    tache: str
    demande: str


def demande_courante(etat: Etat) -> str:
    return etat["messages"][-1].text


def _repondre(llm: BaseChatModel, systeme: SystemMessage, contenu: str) -> dict:
    """Ajoute à la conversation la réponse en texte du LLM."""
    return {"messages": [AIMessage(llm.invoke([systeme, HumanMessage(contenu)]).text)]}


def creer_routeur(llm: BaseChatModel, prompts: Prompts, registre: dict[str, DefinitionAgent],
                  echanges: int, tentatives: int):
    systeme = SystemMessage(prompts.routeur.format(agents=presenter_agents(registre)))
    chaine = llm.with_structured_output(schema_decision(list(registre))).with_retry(stop_after_attempt=tentatives)

    def routeur(etat: Etat) -> dict:
        contenu = baliser(historique=historique(etat["messages"], echanges),
                          demande_analyste=demande_courante(etat))
        decision = chaine.invoke([systeme, HumanMessage(contenu)])
        return {"decision": decision.model_dump(), "enveloppes": None}

    return routeur


def creer_analyse(agent: DefinitionAgent, llm: BaseChatModel, prompts: Prompts, tentatives: int):
    systeme = SystemMessage(consignes(agent, prompts))
    chaine = llm.with_structured_output(Enveloppe).with_retry(stop_after_attempt=tentatives)

    def analyse(entree: EntreeAgent) -> dict:
        contenu = baliser(tache=entree["tache"], demande_analyste=entree["demande"])
        enveloppe = chaine.invoke([systeme, HumanMessage(contenu)])
        # Le nom vient du registre, jamais du LLM.
        return {"enveloppes": [enveloppe.model_copy(update={"agent": agent.nom}).model_dump()]}

    return analyse


def creer_synthese(llm: BaseChatModel, prompts: Prompts):
    systeme = SystemMessage(prompts.synthese)

    def synthese(etat: Etat) -> dict:
        enveloppes = json.dumps(etat["enveloppes"], ensure_ascii=False, indent=2)
        return _repondre(llm, systeme, baliser(demande_analyste=demande_courante(etat), enveloppes=enveloppes))

    return synthese


def creer_reponse_directe(llm: BaseChatModel, prompts: Prompts, echanges: int):
    systeme = SystemMessage(prompts.reponse_directe)

    def reponse_directe(etat: Etat) -> dict:
        contenu = baliser(type_demande=etat["decision"]["type_demande"],
                          historique=historique(etat["messages"], echanges),
                          demande_analyste=demande_courante(etat))
        return _repondre(llm, systeme, contenu)

    return reponse_directe
