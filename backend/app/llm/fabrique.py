"""Fabrique de modèles : un fournisseur de plus = une entrée ici et dans la config."""

import warnings

from langchain_core.language_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq

from app.core.config import Config, Fournisseur

# Température ignorée par gemini-3.5-flash-lite : limite acceptée le 26/11, inutile de la répéter à chaque appel.
warnings.filterwarnings("ignore", message=".*fixed sampling.*")

# Pour chaque fournisseur : sa classe LangChain et l'attribut de Config qui porte sa clé.
_FOURNISSEURS: dict[Fournisseur, tuple[type[BaseChatModel], str]] = {
    "gemini": (ChatGoogleGenerativeAI, "gemini_api_key"),
    "groq": (ChatGroq, "groq_api_key"),
}


def creer_llm(config: Config, temperature: float, modele: str | None = None) -> BaseChatModel:
    """Modèle du fournisseur actif. `modele` remplace celui de la config (surcharge par agent)."""
    fournisseur = config.llm.fournisseur
    classe, nom_cle = _FOURNISSEURS[fournisseur]
    cle = getattr(config, nom_cle)
    if cle is None:
        raise ValueError(f"{nom_cle.upper()} manque dans .env (fournisseur actif : {fournisseur}).")
    return classe(
        model=modele or config.llm.modeles[fournisseur],
        temperature=temperature,
        api_key=cle,
        timeout=config.llm.delai_max_s,
        # shortcut: Gemini compte les tentatives, Groq les relances ; écart d'un appel, à unifier si ça gêne
        max_retries=config.llm.tentatives_reseau,
    )
