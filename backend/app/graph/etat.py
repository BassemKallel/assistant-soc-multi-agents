"""État d'une conversation dans le graphe."""

from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


def cumuler(actuelles: list[dict] | None, nouvelles: list[dict] | None) -> list[dict]:
    """Ajoute les enveloppes des agents parallèles ; None vide la liste au début d'une demande."""
    return [] if nouvelles is None else (actuelles or []) + nouvelles


class Etat(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    # Dictionnaires plutôt que modèles Pydantic : le checkpointer SQLite les sérialise sans configuration.
    decision: dict
    enveloppes: Annotated[list[dict], cumuler]
