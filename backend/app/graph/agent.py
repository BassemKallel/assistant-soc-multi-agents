"""Sous-graphe d'un agent : l'analyse, et une pause pour clarification tant que le quota le permet.

Un sous-graphe par agent : dans un graphe plat, la synthèse s'exécutait pendant que d'autres agents
étaient en pause. Ici elle attend la fin de tous les agents.
"""

from collections.abc import Callable
from operator import add
from typing import Annotated, TypedDict

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.agents.registre import DefinitionAgent
from app.core.config import ConfigOutils
from app.graph.appel import chaine_structuree
from app.graph.clarification import conclure, lire_reponses
from app.graph.etat import Etat, cumuler, reunir
from app.graph.noeuds import demande_courante
from app.graph.prompts import Prompts, consignes, historique, lister_precisions, presenter_analyses, prompt_systeme
from app.schemas.enveloppe import EnveloppeAgent, EnveloppeDernierTour
from app.security.validateur_mitre import valider_enveloppe
from app.tools import executer


class EntreeAgent(TypedDict):
    # Un dictionnaire : LangGraph l'enregistre dans SQLite et le relit même en mode strict.
    tache: str
    demande: str
    # Pas le même nom que la sortie « analyses » : le parent enregistrerait les anciennes une 2e fois.
    analyses_precedentes: list[dict]
    historique: str
    cle_masquage: str
    correspondance: Annotated[dict[str, str], reunir]


class EtatAgent(EntreeAgent, total=False):
    questions: list[str]
    precisions: list[dict]  # questions posées et réponses de l'analyste
    clarifications_posees: int  # repart de zéro à chaque demande, avec le sous-graphe
    enveloppes: Annotated[list[dict], cumuler]
    analyses: Annotated[list[dict], add]


class SortieAgent(TypedDict):
    correspondance: Annotated[dict[str, str], reunir]
    enveloppes: Annotated[list[dict], cumuler]
    analyses: Annotated[list[dict], add]


def entree_agent(agent: DefinitionAgent, tache: str, etat: Etat) -> EntreeAgent:
    """Ce que l'agent reçoit pour la demande courante, dans les limites écrites dans son YAML."""
    siennes = [analyse for analyse in etat.get("analyses", []) if analyse["agent"] == agent.nom]
    limite = agent.max_enveloppes_precedentes
    return EntreeAgent(
        tache=tache,
        demande=demande_courante(etat),
        analyses_precedentes=siennes[-limite:] if limite else [],  # [-0:] rendrait tout
        historique=historique(etat["messages"], agent.historique_messages),
        cle_masquage=etat["cle_masquage"],
        correspondance=etat.get("correspondance", {}),
    )


def pre_analyser(agent: DefinitionAgent, etat: EtatAgent, parametres: ConfigOutils) -> list[dict]:
    """Les résultats des outils de l'agent sur le texte brut de la demande : message et réponses données."""
    reponses = [p["reponse"] for p in etat.get("precisions", []) if p["reponse"]]
    resultats = executer(agent.tools, "\n".join([etat["demande"], *reponses]), parametres)
    return [resultat.model_dump() for resultat in resultats]


def creer_graphe_agent(agent: DefinitionAgent, llm: BaseChatModel, prompts: Prompts, tentatives: int,
                       parametres_outils: ConfigOutils, appeler: Callable):
    texte_systeme = consignes(agent, prompts)

    def preparer(systeme: str, schema: type[EnveloppeAgent]):
        return prompt_systeme(systeme, prompts), chaine_structuree(llm, schema, tentatives)

    avec_question = preparer(texte_systeme, EnveloppeAgent)
    sans_question = preparer(f"{texte_systeme}\n{prompts.consigne_dernier_tour}", EnveloppeDernierTour)
    noeud_analyse, noeud_precisions = f"analyse_{agent.nom}", f"precisions_{agent.nom}"

    def analyse(etat: EtatAgent) -> Command:
        blocs = {"tache": etat["tache"]}
        # .get : une pause enregistrée avant ces champs doit pouvoir reprendre.
        if etat.get("analyses_precedentes"):
            blocs["analyses_precedentes"] = presenter_analyses(etat["analyses_precedentes"], prompts.information_non_fournie)
        if etat.get("historique"):
            blocs["historique"] = etat["historique"]
        blocs["demande_analyste"] = etat["demande"]
        if etat.get("precisions"):
            blocs["precisions_analyste"] = lister_precisions(etat["precisions"], prompts.information_non_fournie)
        resultats = pre_analyser(agent, etat, parametres_outils)
        if resultats:
            blocs["resultats_outils"] = resultats  # en structure : appeler() la masque comme le reste
        dernier_tour = etat.get("clarifications_posees", 0) >= agent.max_clarifications
        systeme, chaine = sans_question if dernier_tour else avec_question
        sortie, table = appeler(chaine, systeme, blocs, etat)
        # Le nom vient du registre, jamais du LLM. La liste blanche passe avant la question comme la conclusion.
        nommee = sortie.model_copy(update={"agent": agent.nom})
        enveloppe = valider_enveloppe(nommee, agent.identifiants_autorises, prompts.reference_retiree)
        if enveloppe.statut == "besoin_infos" and not dernier_tour:
            return Command(goto=noeud_precisions, update={"questions": enveloppe.infos_manquantes, "correspondance": table})
        conclusion = conclure(enveloppe, etat.get("precisions", []))
        analyse_conclue = {"agent": agent.nom, "tache": etat["tache"], "demande": etat["demande"],
                           "precisions": etat.get("precisions", []), "outils": resultats, "enveloppe": conclusion}
        return Command(goto=END, update={"enveloppes": [conclusion], "analyses": [analyse_conclue],
                                         "correspondance": table})

    def precisions(etat: EtatAgent) -> dict:
        # Nœud à part : à la reprise, LangGraph le ré-exécute depuis le début, sans refaire l'analyse.
        reponses = interrupt({"agent": agent.nom, "questions": etat["questions"]})
        toutes = etat.get("precisions", []) + lire_reponses(etat["questions"], reponses)
        return {"precisions": toutes, "clarifications_posees": etat.get("clarifications_posees", 0) + 1}

    graphe = StateGraph(EtatAgent, output_schema=SortieAgent)
    graphe.add_node(noeud_analyse, analyse, destinations=(noeud_precisions, END))
    graphe.add_node(noeud_precisions, precisions)
    graphe.add_edge(START, noeud_analyse)
    graphe.add_edge(noeud_precisions, noeud_analyse)
    return graphe.compile()
