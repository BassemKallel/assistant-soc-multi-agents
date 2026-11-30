"""Registre d'agents : un YAML par agent, validé au démarrage."""

from pathlib import Path

from pydantic import Field, field_validator

from app.core.fichiers import ConfigInvalide, ModeleStrict, lire_yaml
from app.tools import OUTILS


class TechniqueMitre(ModeleStrict):
    id: str = Field(pattern=r"^T\d{4}(\.\d{3})?$")
    nom: str = Field(min_length=1)


class FaiblesseCWE(ModeleStrict):
    id: str = Field(pattern=r"^CWE-\d+$")
    nom: str = Field(min_length=1)


class DefinitionAgent(ModeleStrict):
    nom: str = Field(pattern=r"^[a-z][a-z0-9_]*$")  # sert à nommer les nœuds du graphe
    description: str = Field(min_length=1)
    limites: list[str]
    prompt: str = Field(min_length=1)
    infos_indispensables: list[str] = Field(min_length=1)
    max_clarifications: int = Field(default=1, ge=0)
    max_enveloppes_precedentes: int = Field(default=3, ge=0)  # analyses précédentes rendues à l'agent
    historique_messages: int = Field(default=0, ge=0)  # derniers messages de la conversation
    mitre_autorises: list[TechniqueMitre] = Field(min_length=1)
    cwe_autorises: list[FaiblesseCWE]
    modele: str | None = None  # shortcut: vaut pour un seul fournisseur, à indexer par fournisseur si un agent s'en sert
    temperature: float | None = Field(default=None, ge=0, le=2)
    tools: list[str]

    @field_validator("tools")
    @classmethod
    def _outils_connus(cls, noms: list[str]) -> list[str]:
        inconnus = sorted(set(noms) - set(OUTILS))
        if inconnus:
            raise ValueError(f"outil inconnu : {', '.join(inconnus)}")
        if len(set(noms)) != len(noms):
            raise ValueError("un outil est listé deux fois")
        return noms

    @property
    def identifiants_autorises(self) -> frozenset[str]:
        """Sa liste blanche MITRE : techniques ATT&CK et faiblesses CWE."""
        return frozenset(reference.id for reference in (*self.mitre_autorises, *self.cwe_autorises))


def charger_registre(dossier: Path) -> dict[str, DefinitionAgent]:
    """Les agents du dossier, indexés par nom. Une seule définition invalide arrête tout."""
    agents: dict[str, DefinitionAgent] = {}
    for fichier in sorted(f for f in dossier.glob("*") if f.suffix in {".yaml", ".yml"}):
        agent = lire_yaml(fichier, DefinitionAgent)
        if agent.nom in agents:
            raise ConfigInvalide(f"{fichier.name} : le nom « {agent.nom} » est déjà pris")
        agents[agent.nom] = agent
    if not agents:
        raise ConfigInvalide(f"aucun agent dans {dossier}")
    return agents
