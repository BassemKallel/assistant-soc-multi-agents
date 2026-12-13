import json

import pytest
from pydantic import ValidationError

from app.schemas.enveloppe import Enveloppe, EnveloppeAgent, EnveloppeDernierTour
from app.schemas.routage import DecisionRoutage, schema_decision

TACHE = {"agent": "phishing", "tache": "Analyser l'e-mail"}


def test_les_agents_se_deduisent_des_taches():
    decision = DecisionRoutage(
        type_demande="analyse", taches=[TACHE, {"agent": "reseau", "tache": "Lire le log"}]
    )

    assert decision.agents == ["phishing", "reseau"]


def test_agent_hors_registre_refuse_jusque_dans_le_schema():
    schema = schema_decision(["web", "reseau"])

    with pytest.raises(ValidationError):
        schema(type_demande="analyse", taches=[{"agent": "malware", "tache": "x"}])
    assert schema.model_json_schema()["$defs"]["TacheConnue"]["properties"]["agent"]["enum"] == ["web", "reseau"]


@pytest.mark.parametrize("type_demande", ["analyse", "salutation", "hors_sujet"])
def test_une_decision_peut_ne_solliciter_aucun_agent(type_demande):
    assert DecisionRoutage(type_demande=type_demande).agents == []


@pytest.mark.parametrize(
    "donnees",
    [
        {"type_demande": "salutation", "taches": [TACHE]},
        {"type_demande": "analyse", "taches": [TACHE, TACHE]},
        {"type_demande": "analyse", "taches": [{"agent": "phishing", "tache": ""}]},
        {"type_demande": "autre"},
    ],
)
def test_decision_incoherente_refusee(donnees):
    with pytest.raises(ValidationError):
        DecisionRoutage(**donnees)


@pytest.mark.parametrize(
    "donnees",
    [
        {"statut": "termine", "gravite": "elevee", "confiance": 0.8},
        {"statut": "besoin_infos", "infos_manquantes": ["Quel est l'expéditeur ?"]},
        {"statut": "hors_perimetre"},
    ],
)
def test_enveloppe_valide(donnees):
    assert Enveloppe(agent="phishing", **donnees).statut == donnees["statut"]


@pytest.mark.parametrize(
    "donnees",
    [
        {"statut": "termine", "confiance": 0.8},
        {"statut": "termine", "gravite": "elevee"},
        {"statut": "termine", "gravite": "elevee", "confiance": 1.5},
        {"statut": "besoin_infos"},
        {"statut": "hors_perimetre", "gravite": "inconnue"},
    ],
)
def test_enveloppe_incomplete_ou_hors_bornes_refusee(donnees):
    with pytest.raises(ValidationError):
        Enveloppe(agent="phishing", **donnees)


def test_conclusion_incomplete_sans_gravite_acceptee_du_code_mais_pas_du_llm():
    donnees = {"agent": "phishing", "statut": "termine", "infos_manquantes": ["Le corps du message ?"]}

    assert Enveloppe(**donnees).gravite is None
    with pytest.raises(ValidationError):
        EnveloppeAgent(**donnees)
    assert EnveloppeAgent(**donnees, gravite="faible", confiance=0.3).confiance == 0.3


@pytest.mark.parametrize("schema", [EnveloppeAgent, EnveloppeDernierTour, schema_decision(["web", "reseau"])])
def test_aucune_note_de_developpeur_ne_part_dans_le_schema_envoye_au_llm(schema):
    assert "description" not in json.dumps(schema.model_json_schema())


def test_au_dernier_tour_le_schema_ne_mentionne_plus_besoin_infos():
    assert "besoin_infos" not in json.dumps(EnveloppeDernierTour.model_json_schema())
