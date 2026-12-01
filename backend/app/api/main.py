"""Lancement du serveur, depuis backend/ : uv run python -m uvicorn app.api.main:creer --factory

L'API n'a pas d'authentification : elle reste sur 127.0.0.1, l'adresse par défaut d'uvicorn.
"""

from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI

from app.agents.registre import charger_registre
from app.api.app import creer_app
from app.core.config import Config
from app.core.fichiers import lire_yaml
from app.graph.prompts import Prompts
from app.llm.fabrique import creer_llm
from app.storage.conversations import ouvrir_checkpointer


def creer() -> FastAPI:
    config = Config()
    ouverture = ouvrir_checkpointer(config)
    memoire = ouverture.__enter__()  # gardé ouvert tant que le serveur tourne

    @asynccontextmanager
    async def cycle(_app: FastAPI):
        try:
            yield
        finally:
            ouverture.__exit__(None, None, None)

    return creer_app(config, charger_registre(config.dossier_agents),
                     lire_yaml(config.fichier_orchestrateur, Prompts), partial(creer_llm, config), memoire,
                     lifespan=cycle)
