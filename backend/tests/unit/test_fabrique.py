"""Construction des modèles, sans appel réseau."""

import pytest
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq

from app.llm.fabrique import creer_llm


@pytest.mark.parametrize(
    ("fournisseur", "classe", "attribut_modele"),
    [("gemini", ChatGoogleGenerativeAI, "model"), ("groq", ChatGroq, "model_name")],
)
def test_construit_le_modele_du_fournisseur_actif(charger_config, fournisseur, classe, attribut_modele):
    config = charger_config(
        f"LLM__FOURNISSEUR={fournisseur}\n{fournisseur.upper()}_API_KEY=cle-factice\n"
    )

    llm = creer_llm(config, temperature=0.2)

    assert isinstance(llm, classe)
    assert getattr(llm, attribut_modele) == config.llm.modeles[fournisseur]
    assert llm.temperature == 0.2


def test_surcharge_du_modele(charger_config):
    config = charger_config("GEMINI_API_KEY=cle-factice\n")

    assert creer_llm(config, temperature=0.2, modele="gemini-3.8-flash").model == "gemini-3.8-flash"


def test_cle_manquante_nommee_dans_l_erreur(charger_config):
    config = charger_config("LLM__FOURNISSEUR=groq\nGEMINI_API_KEY=cle-factice\n")

    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        creer_llm(config, temperature=0.2)
