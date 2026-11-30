"""L'API : conversations, messages, reprises et relances, avec la réponse en flux SSE (ARCHITECTURE.md §9)."""

from collections.abc import Iterator
from queue import SimpleQueue
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.types import Command
from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

from app.agents.registre import DefinitionAgent
from app.api.flux import messages_de, questions_en_attente
from app.api.traitement import Traitements
from app.core.config import Config
from app.core.logs import configurer_journal
from app.graph.clarification import valider_reponses
from app.graph.construction import FabriqueLLM, construire_graphe
from app.graph.prompts import Prompts
from app.security.masquage import secrets_reconnus
from app.storage.conversations import Conversations


def _encodable(texte: str) -> str:
    # Une moitié de caractère (« \ud800 ») ferait échouer l'écriture, avec le texte dans la trace d'erreur.
    texte.encode("utf-8")
    return texte


Texte = Annotated[str, AfterValidator(_encodable)]


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contenu: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1), AfterValidator(_encodable)]


class Reprise(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reponses: dict[Texte, list[Texte | None]]  # identifiant d'interruption → une réponse par question


def creer_app(config: Config, registre: dict[str, DefinitionAgent], prompts: Prompts, fabrique: FabriqueLLM,
              checkpointer: BaseCheckpointSaver, lifespan=None) -> FastAPI:
    """L'application et ses protections ; le faux LLM des tests passe par `fabrique`."""
    configurer_journal(config.niveau_logs)
    app = FastAPI(title="Assistant SOC multi-agents", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=config.cors_origines, allow_methods=["GET", "POST"],
                       allow_headers=["content-type"])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.hotes_autorises)

    @app.exception_handler(RequestValidationError)
    def corps_invalide(*_) -> JSONResponse:
        # Sans le détail de FastAPI, qui répète ce qui a été reçu.
        return JSONResponse({"detail": "corps de requête invalide"}, status_code=422)

    graphe = construire_graphe(config, registre, prompts, fabrique, checkpointer)
    conversations = Conversations(config.sqlite_chemin)
    _ajouter_les_routes(app, conversations, Traitements(graphe, prompts, conversations), config.titre_longueur_max)
    return app


def _ajouter_les_routes(app: FastAPI, conversations: Conversations, traitements: Traitements, longueur_titre: int):
    def existante(identifiant: str) -> dict:
        conversation = conversations.obtenir(identifiant)
        if conversation is None:
            raise HTTPException(404, "conversation inconnue")
        return conversation

    @app.post("/conversations", status_code=201)
    def creer_conversation() -> dict:
        return conversations.creer()

    @app.get("/conversations")
    def lister_conversations() -> list[dict]:
        return conversations.lister()

    @app.get("/conversations/{identifiant}")
    def lire_conversation(conversation: Annotated[dict, Depends(existante)]) -> dict:
        instantane, etat = traitements.lire(conversation["id"])
        return {**conversation, "etat": etat, "messages": messages_de(instantane),
                "questions": questions_en_attente(instantane, etat),
                "analyses": instantane.values.get("analyses", []),
                # Pour que le rapport les cache : les messages en clair sont déjà dans cette réponse.
                "secrets": secrets_reconnus(instantane.values.get("correspondance", {}))}

    _ajouter_les_flux(app, conversations, traitements, longueur_titre, existante)


def _ajouter_les_flux(app: FastAPI, conversations: Conversations, traitements: Traitements, longueur_titre: int,
                      existante):
    """Les 3 routes qui lancent un traitement. Leurs dépendances refusent avant que le flux commence."""

    def message_lance(message: Message, conversation: Annotated[dict, Depends(existante)]) -> SimpleQueue:
        def preparer(_):
            conversations.titrer(conversation["id"], " ".join(message.contenu.split())[:longueur_titre])
            return {"messages": [HumanMessage(message.contenu)]}

        return traitements.lancer(conversation["id"], "message", "terminee", preparer)

    def reprise_lancee(reprise: Reprise, conversation: Annotated[dict, Depends(existante)]) -> SimpleQueue:
        def preparer(instantane):
            try:
                valider_reponses(reprise.reponses, instantane.interrupts)
            except ValueError as erreur:
                raise HTTPException(422, str(erreur)) from erreur
            return Command(resume=reprise.reponses)

        return traitements.lancer(conversation["id"], "reprise", "questions", preparer)

    def relance_lancee(conversation: Annotated[dict, Depends(existante)]) -> SimpleQueue:
        # None : LangGraph reprend où il s'est arrêté ; seul ce qui n'a pas abouti repart.
        return traitements.lancer(conversation["id"], "relance", "a_relancer", lambda _: None)

    def diffuser(file: SimpleQueue) -> Iterator[ServerSentEvent]:
        while (evenement := file.get()) is not None:
            nom, donnees = evenement
            yield ServerSentEvent(event=nom, data=donnees)

    @app.post("/conversations/{identifiant}/messages", response_class=EventSourceResponse)
    def envoyer_message(file: Annotated[SimpleQueue, Depends(message_lance)]):
        yield from diffuser(file)

    @app.post("/conversations/{identifiant}/resume", response_class=EventSourceResponse)
    def reprendre(file: Annotated[SimpleQueue, Depends(reprise_lancee)]):
        yield from diffuser(file)

    @app.post("/conversations/{identifiant}/relancer", response_class=EventSourceResponse)
    def relancer(file: Annotated[SimpleQueue, Depends(relance_lancee)]):
        yield from diffuser(file)
