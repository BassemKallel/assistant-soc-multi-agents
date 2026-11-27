"""Décision de routage : la sortie structurée du routeur."""

from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

TypeDemande = Literal["analyse", "salutation", "question_generale", "hors_sujet"]


class Tache(BaseModel):
    agent: str
    tache: str = Field(min_length=1)


class DecisionRoutage(BaseModel):
    type_demande: TypeDemande
    taches: list[Tache] = Field(default_factory=list)

    @property
    def agents(self) -> list[str]:
        return [t.agent for t in self.taches]

    @model_validator(mode="after")
    def _coherente(self) -> Self:
        if self.taches and self.type_demande != "analyse":
            raise ValueError(f"une demande « {self.type_demande} » ne confie aucune tâche")
        if len(set(self.agents)) != len(self.agents):
            raise ValueError("un agent reçoit au plus une tâche")
        return self


def schema_decision(noms_agents: list[str]) -> type[DecisionRoutage]:
    """Décision dont les noms d'agents sont restreints au registre, jusque dans le schéma JSON."""

    class TacheConnue(Tache):
        agent: Literal[tuple(noms_agents)]  # type: ignore[valid-type]

    class Decision(DecisionRoutage):
        taches: list[TacheConnue] = Field(default_factory=list)

    return Decision
