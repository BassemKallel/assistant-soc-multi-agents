"""Les traitements : un à la fois par conversation, menés au bout dans leur fil, client connecté ou non."""

import logging
from collections.abc import Callable
from queue import SimpleQueue
from threading import Lock, Thread
from time import monotonic

from fastapi import HTTPException
from langgraph.types import StateSnapshot

from app.api.erreurs import type_erreur
from app.api.flux import agents_conclus, etat_de, evenements, fin_de
from app.core.logs import journaliser
from app.graph.prompts import Prompts
from app.storage.conversations import Conversations


def config_de(identifiant: str) -> dict:
    """La config LangGraph d'une conversation : son identifiant est le `thread_id`."""
    return {"configurable": {"thread_id": identifiant}}


class Traitements:
    def __init__(self, graphe, prompts: Prompts, conversations: Conversations):
        self.graphe, self.prompts, self.conversations = graphe, prompts, conversations
        # shortcut: verrous en mémoire, pour un seul processus serveur ; à porter en base s'il en faut plusieurs
        self._verrous: dict[str, Lock] = {}

    def lire(self, identifiant: str) -> tuple[StateSnapshot, str]:
        """Ce que le graphe a enregistré, et l'état de la conversation."""
        verrou = self._verrou(identifiant)
        en_cours = verrou.locked()
        instantane = self.graphe.get_state(config_de(identifiant))
        # Verrou relu : un traitement a pu commencer pendant la lecture.
        return instantane, etat_de(instantane, en_cours or verrou.locked(), self.conversations.en_traitement(identifiant))

    def lancer(self, identifiant: str, action: str, etat_requis: str,
               preparer: Callable[[StateSnapshot], object]) -> SimpleQueue:
        """Démarre un traitement si l'état le permet, et rend la file où il dépose ses événements.

        `preparer` reçoit l'état et rend l'entrée du graphe ; il peut encore refuser la demande.
        """
        verrou = self._verrou(identifiant)
        if not verrou.acquire(blocking=False):
            raise HTTPException(409, {"etat": "en_cours"})
        try:
            instantane = self.graphe.get_state(config_de(identifiant))
            etat = etat_de(instantane, False, self.conversations.en_traitement(identifiant))
            if etat != etat_requis:
                raise HTTPException(409, {"etat": etat})
            sortie = SimpleQueue()
            # Un fil à part, qui garde le verrou : le traitement va au bout même si le client coupe.
            Thread(target=self._executer, daemon=True,
                   args=(identifiant, action, preparer(instantane), sortie, verrou)).start()
        except BaseException:
            verrou.release()
            raise
        return sortie

    def _verrou(self, identifiant: str) -> Lock:
        return self._verrous.setdefault(identifiant, Lock())

    def _executer(self, identifiant: str, action: str, entree, sortie: SimpleQueue, verrou: Lock) -> None:
        """Corps du fil. Dépose (nom, données) dans `sortie`, puis None, et rend le verrou."""
        fin = None
        try:
            # Reste marqué si le serveur s'arrête en route : seul moyen de savoir qu'il faut relancer.
            self.conversations.marquer_en_traitement(identifiant, True)
            try:
                fin = self._derouler(identifiant, action, entree, sortie)
            finally:
                self.conversations.marquer_en_traitement(identifiant, False)
        except Exception as erreur:
            # Rien ne doit remonter au fil : Python écrirait le texte de l'exception, qui peut citer des données.
            self._signaler(identifiant, action, "interne", erreur, sortie)
        finally:
            verrou.release()  # avant `fin` : le client qui la lit peut envoyer la suite aussitôt
            if fin is not None:
                sortie.put(("fin", fin))
            sortie.put(None)

    def _derouler(self, identifiant: str, action: str, entree, sortie: SimpleQueue) -> dict:
        """Progression et erreur éventuelle ; rend le contenu de `fin`."""
        config, debut, agents, statuts = config_de(identifiant), monotonic(), [], {}
        avant = agents_conclus(self.graphe.get_state(config))
        try:
            for nom, donnees in evenements(self.graphe, entree, config):
                if nom == "routage":
                    agents = donnees["agents"]
                elif nom == "agent":
                    statuts[donnees["agent"]] = donnees["statut"]
                sortie.put((nom, donnees))
        except Exception as erreur:
            # Un agent qui réussit après l'échec d'un autre n'est ni émis par le flux, ni rejoué à la relance.
            for agent, donnees in agents_conclus(self.graphe.get_state(config)).items():
                if agent not in avant and agent not in statuts:
                    statuts[agent] = donnees["statut"]
                    sortie.put(("agent", donnees))
            self._signaler(identifiant, action, type_erreur(erreur), erreur, sortie)
        fin = fin_de(self.graphe, config)
        journaliser(logging.INFO, "traitement", conversation=identifiant, action=action, etat=fin["etat"],
                    agents=agents, statuts=statuts, duree_ms=round((monotonic() - debut) * 1000))
        return fin

    def _signaler(self, identifiant: str, action: str, genre: str, erreur: Exception, sortie: SimpleQueue) -> None:
        # Jamais str(erreur), ni dans le journal ni dans l'événement : ce texte peut citer des données de l'analyste.
        journaliser(logging.ERROR, "erreur", conversation=identifiant, action=action, type=genre,
                    exception=type(erreur).__name__)
        sortie.put(("erreur", {"type": genre, "message": getattr(self.prompts.messages_erreur, genre)}))
