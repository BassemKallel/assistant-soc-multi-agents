"""Outils de pré-analyse : des fonctions locales, sans réseau, que l'analyse exécute avant l'appel au LLM."""

import logging
from collections.abc import Callable

from app.core.config import ConfigOutils
from app.core.logs import journaliser
from app.schemas.outil import ResultatOutil
from app.tools import classifier_ip

# Un nouvel outil : un module dans ce dossier, et une ligne ici.
OUTILS: dict[str, Callable[[str, ConfigOutils], ResultatOutil]] = {
    classifier_ip.NOM: classifier_ip.classifier_ip,
}


def executer(noms: list[str], texte: str, parametres: ConfigOutils) -> list[ResultatOutil]:
    resultats = []
    for nom in noms:
        try:
            resultats.append(OUTILS[nom](texte, parametres))
        except Exception as erreur:  # un outil ne doit jamais interrompre l'analyse
            # Ni str(erreur) ni le texte : ils peuvent citer des données de l'analyste.
            journaliser(logging.ERROR, "erreur_outil", outil=nom, classe=type(erreur).__name__)
            resultats.append(ResultatOutil(outil=nom, statut="format_non_reconnu"))
    return resultats
