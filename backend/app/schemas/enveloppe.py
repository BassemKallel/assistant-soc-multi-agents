"""Enveloppe : le résultat structuré que rend chaque agent."""

from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

Statut = Literal["termine", "besoin_infos", "hors_perimetre"]
Gravite = Literal["faible", "moyenne", "elevee", "critique"]
SANS_EVALUATION = "le statut « termine » exige gravite et confiance"


class Enveloppe(BaseModel):
    agent: str
    statut: Statut
    constats: list[str] = Field(default_factory=list)
    gravite: Gravite | None = None
    confiance: float | None = Field(default=None, ge=0, le=1)
    recommandations: list[str] = Field(default_factory=list)
    references: list[str] = Field(default_factory=list)
    infos_manquantes: list[str] = Field(default_factory=list)

    @property
    def evaluee(self) -> bool:
        return self.gravite is not None and self.confiance is not None

    @model_validator(mode="after")
    def _complete_selon_le_statut(self) -> Self:
        if self.statut == "termine" and not self.infos_manquantes and not self.evaluee:
            raise ValueError(SANS_EVALUATION)
        if self.statut == "besoin_infos" and not self.infos_manquantes:
            raise ValueError("le statut « besoin_infos » exige infos_manquantes")
        return self


class EnveloppeAgent(Enveloppe):
    """Sortie demandée au LLM : seul le code peut conclure sans gravité ni confiance."""

    @model_validator(mode="after")
    def _terminee_et_evaluee(self) -> Self:
        if self.statut == "termine" and not self.evaluee:
            raise ValueError(SANS_EVALUATION)
        return self
