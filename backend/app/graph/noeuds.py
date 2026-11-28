"""Nœuds du graphe. Chacun reçoit son LLM en paramètre, ce qui le rend testable avec un faux."""

import secrets
from collections.abc import Callable

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage

from app.agents.registre import DefinitionAgent
from app.graph.clarification import composer_avertissement
from app.graph.etat import Etat
from app.graph.prompts import Prompts, historique, presenter_agents, prompt_systeme
from app.schemas.routage import schema_decision


def demande_courante(etat: Etat) -> str:
    return etat["messages"][-1].text


def _repondre(appeler: Callable, llm: BaseChatModel, systeme: SystemMessage, blocs: dict, etat: Etat,
              entete: str = "") -> dict:
    """Ajoute à la conversation la réponse en texte du LLM, précédée de `entete` s'il y en a un."""
    texte, table = appeler(llm, systeme, blocs, etat)
    return {"messages": [AIMessage("\n\n".join(filter(None, [entete, texte])))], "correspondance": table}


def creer_routeur(llm: BaseChatModel, prompts: Prompts, registre: dict[str, DefinitionAgent],
                  echanges: int, tentatives: int, appeler: Callable):
    systeme = prompt_systeme(prompts.routeur.format(agents=presenter_agents(registre)), prompts)
    chaine = llm.with_structured_output(schema_decision(list(registre))).with_retry(stop_after_attempt=tentatives)

    def routeur(etat: Etat) -> dict:
        cle = etat.get("cle_masquage") or secrets.token_hex(16)
        blocs = {"historique": historique(etat["messages"], echanges), "demande_analyste": demande_courante(etat)}
        decision, table = appeler(chaine, systeme, blocs, {**etat, "cle_masquage": cle})
        return {"cle_masquage": cle, "correspondance": table, "decision": decision.model_dump(), "enveloppes": None}

    return routeur


def creer_synthese(llm: BaseChatModel, prompts: Prompts, appeler: Callable):
    systeme = prompt_systeme(prompts.synthese, prompts)

    def synthese(etat: Etat) -> dict:
        blocs = {"demande_analyste": demande_courante(etat), "enveloppes": etat["enveloppes"]}
        entete = composer_avertissement(etat["enveloppes"], prompts.avertissement_incomplet, prompts.gravite_non_evaluee)
        return _repondre(appeler, llm, systeme, blocs, etat, entete)

    return synthese


def creer_reponse_directe(llm: BaseChatModel, prompts: Prompts, echanges: int, appeler: Callable):
    systeme = prompt_systeme(prompts.reponse_directe, prompts)

    def reponse_directe(etat: Etat) -> dict:
        blocs = {"type_demande": etat["decision"]["type_demande"],
                 "historique": historique(etat["messages"], echanges),
                 "demande_analyste": demande_courante(etat)}
        return _repondre(appeler, llm, systeme, blocs, etat)

    return reponse_directe
