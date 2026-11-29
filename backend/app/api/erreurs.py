"""Ce que l'analyste doit comprendre d'un échec. Les types viennent de LangChain, communs aux fournisseurs."""

from json import JSONDecodeError

import httpx
import httpx2  # bibliothèque HTTP du client Gemini
from langchain_core.exceptions import ModelError, ModelRateLimitError, ModelTimeoutError, OutputParserException
from pydantic import ValidationError

# Du plus précis au plus large : le premier type qui correspond l'emporte.
_CLASSES = (
    ("quota", (ModelRateLimitError,)),
    ("delai", (ModelTimeoutError, TimeoutError, httpx.TimeoutException, httpx2.TimeoutException)),
    # Les 3 derniers : réponse illisible, ou sortie refusée à toutes les tentatives.
    ("fournisseur", (ModelError, httpx.TransportError, httpx2.TransportError, JSONDecodeError,
                     OutputParserException, ValidationError)),
)


def type_erreur(erreur: Exception) -> str:
    return next((nom for nom, classes in _CLASSES if isinstance(erreur, classes)), "interne")
