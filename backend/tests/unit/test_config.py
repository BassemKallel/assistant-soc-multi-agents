import pytest
from pydantic import ValidationError

from app.core.config import BACKEND


def test_valeurs_du_yaml(charger_config):
    config = charger_config("GEMINI_API_KEY=\n")

    assert config.llm.fournisseur == "gemini"
    assert config.llm.temperatures.routeur == 0
    assert config.historique_routeur == 6
    assert config.sqlite_chemin == BACKEND / "data" / "conversations.sqlite"
    assert config.gemini_api_key is None


def test_env_surcharge_une_cle_imbriquee_sans_effacer_les_autres(charger_config):
    config = charger_config("LLM__FOURNISSEUR=groq\nGROQ_API_KEY=cle-factice\n")

    assert config.llm.fournisseur == "groq"
    assert set(config.llm.modeles) == {"gemini", "groq"}
    assert config.groq_api_key.get_secret_value() == "cle-factice"
    assert "cle-factice" not in repr(config)


def test_variable_d_environnement_prioritaire_sur_env(charger_config, monkeypatch):
    monkeypatch.setenv("HISTORIQUE_ROUTEUR", "3")

    assert charger_config("HISTORIQUE_ROUTEUR=4\n").historique_routeur == 3


def test_fournisseur_inconnu_refuse(charger_config):
    with pytest.raises(ValidationError):
        charger_config("LLM__FOURNISSEUR=autre\n")


def test_un_motif_de_secret_invalide_empeche_le_demarrage(charger_config):
    with pytest.raises(ValidationError):
        charger_config('MOTIFS_SECRETS=["("]\n')
