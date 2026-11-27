"""Règles de la clarification : fonctions pures, sans LLM ni graphe."""

from app.schemas.enveloppe import Enveloppe


def lire_reponses(questions: list[str], valeur: object) -> list[dict]:
    """Une précision par question à partir de la valeur de reprise ; absente ou vide : `reponse` à None."""
    # Frontière : la valeur vient de l'extérieur (CLI aujourd'hui, API ensuite).
    if isinstance(valeur, str):
        valeur = [valeur]
    reponses = valeur if isinstance(valeur, list) else []
    textes = [str(r).strip() if r is not None else "" for r in reponses]
    textes += [""] * len(questions)
    return [{"question": q, "reponse": r or None} for q, r in zip(questions, textes)]


def conclure(enveloppe: Enveloppe, precisions: list[dict]) -> dict:
    """Enveloppe rendue à la synthèse : garde tout ce qui manque, même si l'agent l'oublie."""
    donnees = enveloppe.model_dump()
    if donnees["statut"] == "besoin_infos":  # quota épuisé
        donnees["statut"] = "termine"
    if donnees["statut"] == "termine":
        dernieres = {p["question"]: p["reponse"] for p in precisions}  # la dernière réponse compte
        sans_reponse = [question for question, reponse in dernieres.items() if reponse is None]
        # shortcut: une même information reformulée par l'agent apparaît deux fois, à rapprocher si ça gêne
        donnees["infos_manquantes"] = list(dict.fromkeys(donnees["infos_manquantes"] + sans_reponse))
    return Enveloppe.model_validate(donnees).model_dump()


def composer_avertissement(enveloppes: list[dict], modele: str, non_evaluee: str) -> str:
    """Une ligne par analyse incomplète ; chaîne vide si toutes sont complètes."""
    incompletes = sorted((e for e in enveloppes if e["statut"] == "termine" and e["infos_manquantes"]),
                         key=lambda e: e["agent"])
    lignes = []
    for e in incompletes:
        ligne = modele.format(agent=e["agent"], infos=" ; ".join(e["infos_manquantes"]))
        lignes.append(ligne if e["gravite"] else f"{ligne} ({non_evaluee})")
    return "\n".join(lignes)
