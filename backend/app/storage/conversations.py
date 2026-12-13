"""Ce qui est gardé dans SQLite : la table des conversations et le checkpointer de LangGraph, un seul fichier."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.sqlite import SqliteSaver

from app.core.config import Config


@contextmanager
def ouvrir_checkpointer(config: Config) -> Iterator[BaseCheckpointSaver]:
    """Le seul checkpointer branché est SQLite : la config n'accepte que cette valeur de `checkpointer`."""
    config.sqlite_chemin.parent.mkdir(parents=True, exist_ok=True)
    with SqliteSaver.from_conn_string(str(config.sqlite_chemin)) as memoire:
        yield memoire


class Conversations:
    """La table `conversations` : `id` (égal au `thread_id` du graphe), titre et date de création."""

    def __init__(self, chemin: Path):
        self.chemin = chemin
        chemin.parent.mkdir(parents=True, exist_ok=True)
        self._executer("CREATE TABLE IF NOT EXISTS conversations (id TEXT PRIMARY KEY, titre TEXT, "
                       "creee_le TEXT NOT NULL, en_traitement INTEGER NOT NULL DEFAULT 0)")

    @contextmanager
    def _connexion(self) -> Iterator[sqlite3.Connection]:
        # Une connexion par opération : les requêtes arrivent de plusieurs fils d'exécution.
        with closing(sqlite3.connect(self.chemin)) as connexion:
            connexion.row_factory = sqlite3.Row
            with connexion:  # valide la transaction
                yield connexion

    def _executer(self, requete: str, valeurs: tuple = ()) -> list[dict]:
        with self._connexion() as connexion:
            return [dict(ligne) for ligne in connexion.execute(requete, valeurs)]

    def creer(self) -> dict:
        conversation = {"id": str(uuid4()), "titre": None, "creee_le": datetime.now(UTC).isoformat()}
        self._executer("INSERT INTO conversations (id, titre, creee_le) VALUES (:id, :titre, :creee_le)", conversation)
        return conversation

    def lister(self) -> list[dict]:
        """La plus récente d'abord."""
        return self._executer("SELECT id, titre, creee_le FROM conversations ORDER BY creee_le DESC, rowid DESC")

    def obtenir(self, identifiant: str) -> dict | None:
        lignes = self._executer("SELECT id, titre, creee_le FROM conversations WHERE id = ?", (identifiant,))
        return lignes[0] if lignes else None

    def marquer_en_traitement(self, identifiant: str, en_traitement: bool) -> None:
        self._executer("UPDATE conversations SET en_traitement = ? WHERE id = ?", (en_traitement, identifiant))

    def en_traitement(self, identifiant: str) -> bool:
        """Vrai tant qu'un traitement commencé n'est pas terminé, même après un arrêt du serveur."""
        lignes = self._executer("SELECT en_traitement FROM conversations WHERE id = ?", (identifiant,))
        return bool(lignes and lignes[0]["en_traitement"])

    def titrer(self, identifiant: str, titre: str) -> None:
        """Donne son titre à une conversation qui n'en a pas encore."""
        self._executer("UPDATE conversations SET titre = ? WHERE id = ? AND titre IS NULL", (titre, identifiant))
