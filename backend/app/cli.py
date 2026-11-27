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

from app.agents.registre import charger_registre
from app.core.config import Config
from app.core.fichiers import lire_yaml
from app.graph.construction import construire_graphe
from app.graph.prompts import Prompts
from app.llm.fabrique import creer_llm

# Température ignorée par gemini-3.5-flash-lite : limite acceptée le 26/11, inutile de la répéter à chaque appel.
warnings.filterwarnings("ignore", message=".*fixed sampling.*")


def lire_demande() -> str:
    """Lignes jusqu'à une ligne vide, pour accepter un log collé sur plusieurs lignes."""
    lignes = []
    try:
        while ligne := input("Analyste > " if not lignes else "          "):
            lignes.append(ligne)
    except EOFError:
        pass
    # shortcut: un log qui contient une ligne vide est coupé en deux demandes, à revoir avec l'interface web
    return "\n".join(lignes)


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
        while demande := lire_demande():
            etat = graphe.invoke({"messages": [HumanMessage(demande)]},
                                 {"configurable": {"thread_id": conversation}})
            decision = etat["decision"]
            agents = ", ".join(t["agent"] for t in decision["taches"]) or "aucun"
            print(f"\n[routage : {decision['type_demande']} | agents : {agents}]\n")
            print(etat["messages"][-1].content, "\n")


if __name__ == "__main__":
    main()
