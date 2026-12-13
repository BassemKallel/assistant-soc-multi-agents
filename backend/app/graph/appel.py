"""Seul chemin vers le LLM : masquer les données, les baliser, appeler, restaurer la sortie.

L'état garde le texte brut ; le fournisseur ne reçoit que des marqueurs (ADR 0005).
"""

import json

from langchain_core.exceptions import OutputParserException
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_core.runnables import Runnable
from pydantic import BaseModel, ValidationError

from app.graph.prompts import baliser
from app.schemas.outil import CHAMPS_ECRITS_PAR_LE_CODE
from app.security.anti_injection import neutraliser
from app.security.masquage import Regles, masquer_structure, parcourir, restaurer


def chaine_structuree(llm: BaseChatModel, schema: type[BaseModel], tentatives: int) -> Runnable:
    """Sortie structurée, redemandée seulement si Pydantic la refuse.

    Pas de nouvelle tentative ici pour le fournisseur : son client en fait déjà, et un 429 coûterait le double.
    """
    return llm.with_structured_output(schema).with_retry(
        retry_if_exception_type=(OutputParserException, ValidationError), stop_after_attempt=tentatives)


def appeler(regles: Regles, llm: Runnable, systeme: SystemMessage, blocs: dict, etat: dict):
    """La sortie du LLM avec les vraies valeurs (modèle Pydantic revalidé, ou texte), et la table de cet appel.

    `blocs` associe chaque balise à un texte ou à une structure, envoyée en JSON après masquage.
    `etat` porte la clé de masquage et la table de la conversation. Le prompt système vient de la
    config : il ne porte aucune donnée de l'analyste.
    """
    connues = etat.get("correspondance", {})
    masques, table = masquer_structure(blocs, etat["cle_masquage"], regles, connues, CHAMPS_ECRITS_PAR_LE_CODE)
    # Neutraliser chaque texte avant JSON : un saut de ligne y devient « \n » et cacherait la balise.
    contenu = baliser(**{nom: v if isinstance(v, str)
                         else json.dumps(parcourir(v, neutraliser), ensure_ascii=False, indent=2)
                         for nom, v in masques.items()})
    sortie = llm.invoke([systeme, HumanMessage(contenu)])
    toutes = {**connues, **table}
    if isinstance(sortie, BaseMessage):  # lui aussi un modèle Pydantic : à tester en premier
        return restaurer(sortie.text, toutes), table
    return type(sortie).model_validate(restaurer(sortie.model_dump(), toutes)), table
