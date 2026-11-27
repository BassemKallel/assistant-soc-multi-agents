"""Nœuds du graphe. Chacun reçoit son LLM en paramètre, ce qui le rend testable avec un faux."""

import json

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.agents.registre import DefinitionAgent
from app.graph.clarification import composer_avertissement
from app.graph.etat import Etat
from app.graph.prompts import Prompts, baliser, historique, presenter_agents
from app.schemas.routage import schema_decision


def demande_courante(etat: Etat) -> str:
    return etat["messages"][-1].text


def _repondre(llm: BaseChatModel, systeme: SystemMessage, contenu: str, entete: str = "") -> dict:
    """Ajoute à la conversation la réponse en texte du LLM, précédée de `entete` s'il y en a un."""
    texte = llm.invoke([systeme, HumanMessage(contenu)]).text
    return {"messages": [AIMessage("\n\n".join(filter(None, [entete, texte])))]}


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


def creer_synthese(llm: BaseChatModel, prompts: Prompts):
    systeme = SystemMessage(prompts.synthese)

    def synthese(etat: Etat) -> dict:
        enveloppes = json.dumps(etat["enveloppes"], ensure_ascii=False, indent=2)
        contenu = baliser(demande_analyste=demande_courante(etat), enveloppes=enveloppes)
        entete = composer_avertissement(etat["enveloppes"], prompts.avertissement_incomplet, prompts.gravite_non_evaluee)
        return _repondre(llm, systeme, contenu, entete)

    return synthese


def creer_reponse_directe(llm: BaseChatModel, prompts: Prompts, echanges: int):
    systeme = SystemMessage(prompts.reponse_directe)

    def reponse_directe(etat: Etat) -> dict:
        contenu = baliser(type_demande=etat["decision"]["type_demande"],
                          historique=historique(etat["messages"], echanges),
                          demande_analyste=demande_courante(etat))
        return _repondre(llm, systeme, contenu)

    return reponse_directe
