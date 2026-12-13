"""Configuration : config/settings.yaml, surchargé par .env puis par l'environnement."""

import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, SecretStr, field_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)

BACKEND = Path(__file__).resolve().parents[2]
Fournisseur = Literal["gemini", "groq"]


class Temperatures(BaseModel):
    routeur: float
    agents: float
    synthese: float


class ConfigLLM(BaseModel):
    fournisseur: Fournisseur
    modeles: dict[Fournisseur, str]
    temperatures: Temperatures
    delai_max_s: float = Field(gt=0)
    tentatives_reseau: int = Field(ge=1)
    tentatives_sortie: int = Field(ge=1)


class ConfigOutils(BaseModel):
    entrees_max: int = Field(ge=1)  # par outil et par appel : les entrées en trop sont écartées et comptées


class Config(BaseSettings):
    model_config = SettingsConfigDict(
        yaml_file=BACKEND / "config" / "settings.yaml",
        yaml_file_encoding="utf-8",
        env_file=BACKEND.parent / ".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        env_ignore_empty=True,
    )

    llm: ConfigLLM
    dossier_agents: Path
    fichier_orchestrateur: Path
    sqlite_chemin: Path
    checkpointer: Literal["sqlite"]  # PostgresSaver est une perspective
    titre_longueur_max: int = Field(ge=1)
    hotes_autorises: list[str] = Field(min_length=1)
    masquage_actif: bool
    domaines_internes: list[str]
    motifs_secrets: list[re.Pattern[str]]  # compilés au chargement : un motif invalide empêche le démarrage
    historique_routeur: int = Field(ge=0)
    outils: ConfigOutils
    cors_origines: list[str]
    niveau_logs: Literal["DEBUG", "INFO", "WARNING", "ERROR"]
    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None

    @field_validator("dossier_agents", "fichier_orchestrateur", "sqlite_chemin")
    @classmethod
    def _depuis_backend(cls, chemin: Path) -> Path:
        # Sans ça, un chemin relatif dépendrait du dossier de lancement.
        return BACKEND / chemin

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # Du plus prioritaire au moins prioritaire.
        return init_settings, env_settings, dotenv_settings, YamlConfigSettingsSource(settings_cls)
