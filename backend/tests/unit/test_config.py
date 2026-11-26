import pytest
from pydantic import ValidationError

from app.core.config import BACKEND, Config


@pytest.fixture(autouse=True)
def environnement_propre(monkeypatch):
    for nom in ("LLM__FOURNISSEUR", "GEMINI_API_KEY", "GROQ_API_KEY", "HISTORIQUE_ROUTEUR"):
        monkeypatch.delenv(nom, raising=False)


def charger(tmp_path, contenu_env=""):
    """Charge la config avec un .env de test, jamais le vrai."""
    fichier = tmp_path / ".env"
    fichier.write_text(contenu_env, encoding="utf-8")
    return Config(_env_file=fichier)


def test_valeurs_du_yaml(tmp_path):
    config = charger(tmp_path, "GEMINI_API_KEY=\n")

    assert config.llm.fournisseur == "gemini"
    assert config.llm.temperatures.routeur == 0
    assert config.historique_routeur == 6
    assert config.sqlite_chemin == BACKEND / "data" / "conversations.sqlite"
    assert config.gemini_api_key is None


def test_env_surcharge_une_cle_imbriquee_sans_effacer_les_autres(tmp_path):
    config = charger(tmp_path, "LLM__FOURNISSEUR=groq\nGROQ_API_KEY=cle-factice\n")

    assert config.llm.fournisseur == "groq"
    assert set(config.llm.modeles) == {"gemini", "groq"}
    assert config.groq_api_key.get_secret_value() == "cle-factice"
    assert "cle-factice" not in repr(config)


def test_variable_d_environnement_prioritaire_sur_env(tmp_path, monkeypatch):
    monkeypatch.setenv("HISTORIQUE_ROUTEUR", "3")

    assert charger(tmp_path, "HISTORIQUE_ROUTEUR=4\n").historique_routeur == 3


def test_fournisseur_inconnu_refuse(tmp_path):
    with pytest.raises(ValidationError):
        charger(tmp_path, "LLM__FOURNISSEUR=autre\n")
