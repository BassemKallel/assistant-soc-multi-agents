import pytest

from app.agents.registre import charger_registre
from app.core.fichiers import ConfigInvalide

AGENT = """
nom: essai
description: Agent de test
limites: []
prompt: Analyse.
infos_indispensables: [Un log]
mitre_autorises: [{id: T1110, nom: Brute Force}]
cwe_autorises: []
tools: []
"""


def test_les_trois_agents_du_depot(charger_config):
    registre = charger_registre(charger_config().dossier_agents)

    assert set(registre) == {"phishing", "web", "reseau"}
    for agent in registre.values():
        assert 10 <= len(agent.mitre_autorises) <= 15, agent.nom
        assert agent.max_clarifications == 1
        assert agent.tools == ["classifier_ip"], agent.nom


def test_la_regle_de_partage_de_la_force_brute_est_lue_par_le_routeur(charger_config):
    registre = charger_registre(charger_config().dossier_agents)

    for nom in ("web", "reseau"):
        assert "force brute" in registre[nom].description


@pytest.mark.parametrize("extension", ["yaml", "yml"])
def test_un_nouveau_fichier_ajoute_un_agent(tmp_path, extension):
    (tmp_path / f"essai.{extension}").write_text(AGENT, encoding="utf-8")

    assert list(charger_registre(tmp_path)) == ["essai"]


@pytest.mark.parametrize(
    ("contenu", "indice"),
    [
        (AGENT.replace("tools: []", "outils: []"), "outils"),
        (AGENT.replace("tools: []", "tools: [classifier_ip, devine_tout]"), "devine_tout"),
        (AGENT.replace("tools: []", "tools: [classifier_ip, classifier_ip]"), "deux fois"),
        (AGENT.replace("prompt: Analyse.\n", ""), "prompt"),
        (AGENT.replace("T1110", "T11"), "mitre_autorises"),
        (AGENT.replace("nom: essai", "nom: Agent Essai"), "nom"),
        ("nom: [", "essai.yaml"),
        ("", "essai.yaml"),
    ],
)
def test_une_definition_invalide_nomme_le_fichier_et_le_champ(tmp_path, contenu, indice):
    (tmp_path / "essai.yaml").write_text(contenu, encoding="utf-8")

    with pytest.raises(ConfigInvalide, match="essai.yaml") as erreur:
        charger_registre(tmp_path)

    assert indice in str(erreur.value)


def test_deux_agents_de_meme_nom_refuses(tmp_path):
    for fichier in ("a.yaml", "b.yaml"):
        (tmp_path / fichier).write_text(AGENT, encoding="utf-8")

    with pytest.raises(ConfigInvalide, match="b.yaml"):
        charger_registre(tmp_path)


def test_dossier_sans_agent_refuse(tmp_path):
    with pytest.raises(ConfigInvalide):
        charger_registre(tmp_path)


def test_les_champs_de_contexte_ont_les_valeurs_par_defaut_du_contexte(tmp_path):
    (tmp_path / "essai.yaml").write_text(AGENT, encoding="utf-8")

    agent = charger_registre(tmp_path)["essai"]

    assert (agent.max_enveloppes_precedentes, agent.historique_messages) == (3, 0)


@pytest.mark.parametrize("champ", ["max_enveloppes_precedentes", "historique_messages"])
def test_un_champ_de_contexte_negatif_est_refuse(tmp_path, champ):
    (tmp_path / "essai.yaml").write_text(f"{AGENT}{champ}: -1\n", encoding="utf-8")

    with pytest.raises(ConfigInvalide, match=champ):
        charger_registre(tmp_path)
