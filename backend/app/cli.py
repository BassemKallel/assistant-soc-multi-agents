"""Script en ligne de commande : une conversation avec l'orchestrateur, gardée dans SQLite.

Lancement depuis backend/ : uv run python -m app.cli [--conversation ID]
"""

import argparse
import sys
import warnings
from functools import partial
from uuid import uuid4

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command, Interrupt

from app.agents.registre import charger_registre
from app.core.config import Config
from app.core.fichiers import lire_yaml
from app.graph.construction import construire_graphe
from app.graph.prompts import Prompts
from app.llm.fabrique import creer_llm

# Température ignorée par gemini-3.5-flash-lite : limite acceptée le 26/11, inutile de la répéter à chaque appel.
warnings.filterwarnings("ignore", message=".*fixed sampling.*")


def lire_demande(invite: str = "Analyste > ") -> str | None:
    """Lignes jusqu'à une ligne vide, pour accepter un log collé sur plusieurs lignes.

    None quand l'entrée est fermée sans rien : l'analyste quitte, ce qui n'est pas une réponse vide.
    """
    lignes = []
    try:
        while ligne := input(invite if not lignes else " " * len(invite)):
            lignes.append(ligne)
    except EOFError:
        if not lignes:
            return None
    # shortcut: une ligne vide coupe un log en deux (la suite répond à la question suivante), à revoir avec l'interface web
    return "\n".join(lignes)


def saisir_reponses(interruptions: tuple[Interrupt, ...]) -> dict | None:
    """Pour chaque interruption, une réponse par question ; None si l'analyste quitte en route."""
    # shortcut: quitter perd les réponses déjà saisies, l'interface web les enverra ensemble
    reprise = {}
    for attente in sorted(interruptions, key=lambda i: i.value["agent"]):
        agent, questions = attente.value["agent"], attente.value["questions"]
        reponses = []
        for numero, question in enumerate(questions, 1):
            print(f"\n[{agent}] Question {numero}/{len(questions)} : {question}")
            print("(ligne vide = information non fournie)")
            reponse = lire_demande("Réponse > ")
            if reponse is None:
                return None
            reponses.append(reponse)
        reprise[attente.id] = reponses
    return reprise


def attendre_les_reponses(graphe, config: dict) -> bool:
    """Pose les questions en attente jusqu'à la fin du traitement ; False si la pause est laissée en place."""
    while interruptions := graphe.get_state(config).interrupts:
        reprise = saisir_reponses(interruptions)
        if reprise is None:
            return False
        graphe.invoke(Command(resume=reprise), config)
    return True


def afficher_reponse(graphe, config: dict) -> None:
    etat = graphe.get_state(config).values
    decision = etat["decision"]
    agents = ", ".join(t["agent"] for t in decision["taches"]) or "aucun"
    print(f"\n[routage : {decision['type_demande']} | agents : {agents}]\n")
    print(etat["messages"][-1].content, "\n")


def terminer_la_demande(graphe, config: dict) -> bool:
    """Pose les questions en attente puis affiche la réponse ; False si l'analyste quitte."""
    if not attendre_les_reponses(graphe, config):
        return False
    afficher_reponse(graphe, config)
    return True


def converser(graphe, config: dict) -> None:
    if graphe.get_state(config).interrupts and not terminer_la_demande(graphe, config):  # conversation rouverte
        return
    while demande := lire_demande():
        graphe.invoke({"messages": [HumanMessage(demande)]}, config)
        if not terminer_la_demande(graphe, config):
            return


def main() -> None:
    for flux in (sys.stdout, sys.stdin):
        flux.reconfigure(encoding="utf-8")  # accents corrects dans la console Windows
    parametres = argparse.ArgumentParser(description="Assistant SOC multi-agents")
    parametres.add_argument("--conversation", help="identifiant d'une conversation à reprendre")
    conversation = parametres.parse_args().conversation or str(uuid4())

    config = Config()
    config.sqlite_chemin.parent.mkdir(parents=True, exist_ok=True)
    with SqliteSaver.from_conn_string(str(config.sqlite_chemin)) as memoire:
        graphe = construire_graphe(
            config,
            charger_registre(config.dossier_agents),
            lire_yaml(config.fichier_orchestrateur, Prompts),
            partial(creer_llm, config),
            memoire,
        )
        print(f"Conversation {conversation}. Terminez un message par une ligne vide ; une ligne vide seule quitte.")
        converser(graphe, {"configurable": {"thread_id": conversation}})


if __name__ == "__main__":
    main()
