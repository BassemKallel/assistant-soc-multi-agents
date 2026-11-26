"""Enveloppe : le résultat structuré que rend chaque agent."""

from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

Statut = Literal["termine", "besoin_infos", "hors_perimetre"]
Gravite = Literal["faible", "moyenne", "elevee", "critique"]


class Enveloppe(BaseModel):
    agent: str
    statut: Statut
    constats: list[str] = Field(default_factory=list)
    gravite: Gravite | None = None
    confiance: float | None = Field(default=None, ge=0, le=1)
    recommandations: list[str] = Field(default_factory=list)
    references: list[str] = Field(default_factory=list)
    infos_manquantes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _complete_selon_le_statut(self) -> Self:
        if self.statut == "termine" and (self.gravite is None or self.confiance is None):
            raise ValueError("le statut « termine » exige gravite et confiance")
        if self.statut == "besoin_infos" and not self.infos_manquantes:
            raise ValueError("le statut « besoin_infos » exige infos_manquantes")
        return self
