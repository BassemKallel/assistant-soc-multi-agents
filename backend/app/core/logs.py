"""Journal structuré : une ligne JSON par événement, métadonnées seulement (ARCHITECTURE.md §7)."""

import json
import logging

journal = logging.getLogger("assistant_soc")


def configurer_journal(niveau: str) -> None:
    """Règle ce journal seul : ceux des bibliothèques pourraient écrire des contenus à un niveau bavard."""
    if not journal.handlers:
        journal.addHandler(logging.StreamHandler())
    journal.setLevel(niveau)


def journaliser(niveau: int, evenement: str, **metadonnees) -> None:
    """Ne recevoir que des métadonnées : aucun texte de message, de réponse ou d'exception."""
    journal.log(niveau, json.dumps({"evenement": evenement, **metadonnees}, ensure_ascii=False))
