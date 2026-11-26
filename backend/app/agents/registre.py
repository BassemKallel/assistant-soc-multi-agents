"""Registre d'agents : un YAML par agent, validé au démarrage."""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class _Strict(BaseModel):
    # Un champ mal orthographié doit faire échouer le démarrage, pas être ignoré.
    model_config = ConfigDict(extra="forbid")


class TechniqueMitre(_Strict):
    id: str = Field(pattern=r"^T\d{4}(\.\d{3})?$")
    nom: str = Field(min_length=1)


class FaiblesseCWE(_Strict):
    id: str = Field(pattern=r"^CWE-\d+$")
    nom: str = Field(min_length=1)


class DefinitionAgent(_Strict):
    nom: str = Field(pattern=r"^[a-z][a-z0-9_]*$")  # sert à nommer les nœuds du graphe
    description: str = Field(min_length=1)
    limites: list[str]
    prompt: str = Field(min_length=1)
    infos_indispensables: list[str] = Field(min_length=1)
    max_clarifications: int = Field(default=1, ge=0)
    mitre_autorises: list[TechniqueMitre] = Field(min_length=1)
    cwe_autorises: list[FaiblesseCWE]
    modele: str | None = None  # shortcut: vaut pour un seul fournisseur, à indexer par fournisseur si un agent s'en sert
    temperature: float | None = Field(default=None, ge=0, le=2)
    tools: list[str]


class RegistreInvalide(Exception):
    pass


def charger_registre(dossier: Path) -> dict[str, DefinitionAgent]:
    """Les agents du dossier, indexés par nom. Une seule définition invalide arrête tout."""
    agents: dict[str, DefinitionAgent] = {}
    for fichier in sorted(f for f in dossier.glob("*") if f.suffix in {".yaml", ".yml"}):
        try:
            donnees = yaml.safe_load(fichier.read_text(encoding="utf-8"))
            agent = DefinitionAgent.model_validate(donnees)
        except (yaml.YAMLError, ValidationError) as erreur:
            raise RegistreInvalide(f"{fichier.name} : {erreur}") from erreur
        if agent.nom in agents:
            raise RegistreInvalide(f"{fichier.name} : le nom « {agent.nom} » est déjà pris")
        agents[agent.nom] = agent
    if not agents:
        raise RegistreInvalide(f"aucun agent dans {dossier}")
    return agents
