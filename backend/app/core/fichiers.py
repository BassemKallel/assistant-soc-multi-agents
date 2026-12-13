"""Lecture des fichiers YAML de config/, validés par un modèle Pydantic strict."""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError


class ModeleStrict(BaseModel):
    # Un champ mal orthographié doit faire échouer le démarrage, pas être ignoré.
    model_config = ConfigDict(extra="forbid")


class ConfigInvalide(Exception):
    pass


def lire_yaml[M: BaseModel](fichier: Path, modele: type[M]) -> M:
    try:
        return modele.model_validate(yaml.safe_load(fichier.read_text(encoding="utf-8")))
    except (OSError, yaml.YAMLError, ValidationError) as erreur:
        raise ConfigInvalide(f"{fichier.name} : {erreur}") from erreur
