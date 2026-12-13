"""Du graphe vers l'interface : état, messages et événements d'une conversation (ARCHITECTURE.md §9)."""

from collections.abc import Iterator

from langgraph.types import StateSnapshot


def etat_de(instantane: StateSnapshot, en_cours: bool, inacheve: bool = False) -> str:
    """La seule règle d'état. `inacheve` : un traitement a commencé et ne s'est jamais terminé."""
    if en_cours:  # sans ce cas, un traitement en train de s'exécuter ressemblerait à un échec
        return "en_cours"
    # Des tâches sans nœud « suivant » : une étape jamais appliquée, la synthèse reste à lancer.
    if not instantane.next and not instantane.tasks:
        return "terminee"
    # Erreur active (sans résultat : une tâche réussie à la relance garde l'ancienne) ou arrêt en route.
    # Elle prime sur les questions : leur réponse est déjà enregistrée, une 2e serait ignorée.
    en_erreur = any(tache.error and tache.result is None for tache in instantane.tasks)
    if inacheve or en_erreur or not instantane.interrupts:
        return "a_relancer"
    return "questions"


def questions_en_attente(instantane: StateSnapshot, etat: str) -> list[dict]:
    if etat != "questions":
        return []
    return sorted(({"id": i.id, **i.value} for i in instantane.interrupts), key=lambda q: q["agent"])


def messages_de(instantane: StateSnapshot) -> list[dict]:
    return [{"role": "analyste" if m.type == "human" else "assistant", "contenu": m.text}
            for m in instantane.values.get("messages", [])]


def _annonce(enveloppe: dict) -> dict:
    """Le contenu de l'événement `agent`."""
    return {champ: enveloppe[champ] for champ in ("agent", "statut", "gravite", "confiance")}


def agents_conclus(instantane: StateSnapshot) -> dict[str, dict]:
    """L'annonce de chaque agent qui a conclu dans l'étape pas encore appliquée."""
    return {e["agent"]: _annonce(e) for tache in instantane.tasks if tache.result
            for e in tache.result.get("enveloppes", [])}


def evenements(graphe, entree, config: dict) -> Iterator[tuple[str, dict]]:
    """Les événements de progression d'un traitement, au fil de son exécution."""
    # subgraphs=True : sans lui, les agents parallèles ne sont annoncés qu'à la fin du plus lent.
    for espace, bloc in graphe.stream(entree, config, stream_mode="updates", subgraphs=True):
        if espace or "__metadata__" in bloc:  # interne à un agent, ou rejoué du cache à la reprise
            continue
        for noeud, maj in bloc.items():
            if noeud == "routeur":
                decision = maj["decision"]
                yield "routage", {"type_demande": decision["type_demande"],
                                  "agents": [t["agent"] for t in decision["taches"]]}
            elif noeud.startswith("agent_"):
                for enveloppe in maj.get("enveloppes", []):
                    yield "agent", _annonce(enveloppe)
            elif noeud in ("synthese", "reponse_directe"):
                yield "reponse", {"contenu": maj["messages"][-1].text}


def fin_de(graphe, config: dict) -> dict:
    """Le contenu de l'événement `fin` : l'état atteint et les questions à poser."""
    instantane = graphe.get_state(config)
    etat = etat_de(instantane, en_cours=False)
    return {"etat": etat, "questions": questions_en_attente(instantane, etat)}
