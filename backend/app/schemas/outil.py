"""Résultat d'outil : ce que rend chaque outil de pré-analyse (ARCHITECTURE.md §3)."""

from typing import Literal

from pydantic import BaseModel, Field

# Ces clés ne portent que des mots d'une liste fermée du code : les masquer abîmerait le résultat et laisserait
# deviner un secret égal à l'un de ces mots. Un outil n'y range jamais une donnée de l'analyste.
# (« statut » désigne aussi, dans une enveloppe, une valeur d'une liste fermée.)
CHAMPS_ECRITS_PAR_LE_CODE = frozenset({"outil", "statut", "categorie"})


class ResultatOutil(BaseModel):
    outil: str
    statut: Literal["ok", "rien_trouve", "format_non_reconnu"]
    donnees: dict = Field(default_factory=dict)  # propres à chaque outil
