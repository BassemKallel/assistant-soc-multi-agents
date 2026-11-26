import pytest

from app.core.config import Config


@pytest.fixture(autouse=True)
def environnement_propre(monkeypatch):
    for nom in ("LLM__FOURNISSEUR", "GEMINI_API_KEY", "GROQ_API_KEY", "HISTORIQUE_ROUTEUR"):
        monkeypatch.delenv(nom, raising=False)


@pytest.fixture
def charger_config(tmp_path):
    """Charge la config avec un .env de test, jamais le vrai."""

    def charger(contenu_env=""):
        fichier = tmp_path / ".env"
        fichier.write_text(contenu_env, encoding="utf-8")
        return Config(_env_file=fichier)

    return charger
