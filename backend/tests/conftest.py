import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.registre import charger_registre
from app.core.config import Config
from app.core.fichiers import lire_yaml
from app.graph.construction import construire_graphe
from app.graph.prompts import Prompts


@pytest.fixture(autouse=True)
def environnement_propre(monkeypatch):
    for nom in ("LLM__FOURNISSEUR", "GEMINI_API_KEY", "GROQ_API_KEY", "HISTORIQUE_ROUTEUR",
                "DOMAINES_INTERNES", "MOTIFS_SECRETS", "MASQUAGE_ACTIF", "CHECKPOINTER", "TITRE_LONGUEUR_MAX",
                "HOTES_AUTORISES", "CORS_ORIGINES", "NIVEAU_LOGS", "OUTILS", "OUTILS__ENTREES_MAX"):
        monkeypatch.delenv(nom, raising=False)


@pytest.fixture
def charger_config(tmp_path):
    """Charge la config avec un .env de test, jamais le vrai."""

    def charger(contenu_env=""):
        fichier = tmp_path / ".env"
        fichier.write_text(contenu_env, encoding="utf-8")
        return Config(_env_file=fichier)

    return charger


@pytest.fixture
def construire(charger_config):
    """Graphe réel avec un faux LLM ; `registre` permet de changer la définition d'un agent."""
    config = charger_config()
    prompts = lire_yaml(config.fichier_orchestrateur, Prompts)

    def construire_avec(faux, memoire=None, registre=None):
        faux.registre = registre or charger_registre(config.dossier_agents)
        return construire_graphe(config, faux.registre, prompts, lambda *a, **k: faux, memoire or InMemorySaver())

    return construire_avec


@pytest.fixture
def registre_avec(charger_config):
    """Le vrai registre, avec d'autres valeurs pour des champs d'un agent."""

    def avec(agent, **champs):
        registre = charger_registre(charger_config().dossier_agents)
        registre[agent] = registre[agent].model_copy(update=champs)
        return registre

    return avec
