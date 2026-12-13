"""État d'une conversation dans le graphe."""

from operator import add
from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


def cumuler(actuelles: list[dict] | None, nouvelles: list[dict] | None) -> list[dict]:
    """Ajoute les enveloppes des agents parallèles ; None vide la liste au début d'une demande."""
    return [] if nouvelles is None else (actuelles or []) + nouvelles


def reunir(actuelle: dict[str, str] | None, nouvelle: dict[str, str] | None) -> dict[str, str]:
    """Réunit des tables de correspondance : un marqueur désigne toujours la même valeur."""
    return {**(actuelle or {}), **(nouvelle or {})}


class Etat(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    # Dictionnaires plutôt que modèles Pydantic : le checkpointer SQLite les sérialise sans configuration.
    cle_masquage: str  # clé de masquage de la conversation, créée à la première demande
    correspondance: Annotated[dict[str, str], reunir]  # marqueur → vraie valeur, jamais envoyée au LLM
    decision: dict
    enveloppes: Annotated[list[dict], cumuler]  # celles de la demande courante
    # Toutes les analyses conclues, avec leurs données en clair : jamais vidée (ARCHITECTURE.md §15).
    analyses: Annotated[list[dict], add]
