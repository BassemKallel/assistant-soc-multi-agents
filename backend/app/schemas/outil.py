"""Résultat d'outil : ce que rend chaque outil de pré-analyse (ARCHITECTURE.md §3)."""

from typing import Literal

from pydantic import BaseModel, Field


class ResultatOutil(BaseModel):
    outil: str
    statut: Literal["ok", "rien_trouve", "format_non_reconnu"]
    donnees: dict = Field(default_factory=dict)  # propres à chaque outil
