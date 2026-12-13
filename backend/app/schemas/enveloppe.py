"""Enveloppe : le résultat structuré que rend chaque agent."""

from typing import Literal, Self, get_args

from pydantic import BaseModel, Field, model_validator

Statut = Literal["termine", "besoin_infos", "hors_perimetre"]
Gravite = Literal["faible", "moyenne", "elevee", "critique"]
STATUTS_DU_DERNIER_TOUR = [statut for statut in get_args(Statut) if statut != "besoin_infos"]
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


# Pas de docstring sur les deux classes qui suivent : Pydantic l'enverrait au LLM dans le schéma.


# Sortie demandée au LLM : seul le code peut conclure sans gravité ni confiance.
class EnveloppeAgent(Enveloppe):
    @model_validator(mode="after")
    def _terminee_et_evaluee(self) -> Self:
        if self.statut == "termine" and not self.evaluee:
            raise ValueError(SANS_EVALUATION)
        return self


# Dernière analyse d'une demande : le schéma envoyé ne propose plus besoin_infos. La validation
# l'accepte encore : si le modèle l'écrit quand même, le code conclut à sa place (quota épuisé).
class EnveloppeDernierTour(EnveloppeAgent):
    statut: Statut = Field(json_schema_extra={"enum": STATUTS_DU_DERNIER_TOUR})
