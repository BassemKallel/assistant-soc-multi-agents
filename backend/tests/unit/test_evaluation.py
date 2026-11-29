"""L'outil d'évaluation, avec un faux LLM : fichier de scénarios, score, exécution et reprise."""

import json
import re

import pytest
from langchain_core.exceptions import ModelRateLimitError, ModelTimeoutError
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.registre import charger_registre
from app.core.fichiers import ConfigInvalide, lire_yaml
from app.graph.prompts import Prompts
from tests.eval.evaluer import SCENARIOS, Execution, LimiteDuFournisseur, Scenario, accord, charger, evaluer, lire_lignes, noter, resumer
from tests.faux import ANALYSE, SALUTATION, FauxLLM, besoin

SANS_ATTENTE = Execution(pause_s=0, attente_apres_erreur_s=0, relances_max=2)
SALUT = Scenario(id="S0", categorie="sans_agent", message="Bonjour", agents_attendus=[])
DEUX_AGENTS = Scenario(id="M0", categorie="multi", message="Mail et SSH depuis 203.0.113.45",
                       agents_attendus=["phishing", "reseau"], valeurs_sensibles=["203.0.113.45"])


@pytest.fixture
def registre(charger_config):
    return charger_registre(charger_config().dossier_agents)


@pytest.fixture
def lancer(charger_config, registre, tmp_path):
    """Évalue des scénarios avec un faux LLM ; rend les lignes écrites dans le fichier de résultats."""
    config = charger_config()
    prompts = lire_yaml(config.fichier_orchestrateur, Prompts)
    fichier = tmp_path / "resultats.jsonl"

    def avec(faux, scenarios, mode="complet", execution=SANS_ATTENTE, contexte="modele-a"):
        faux.registre = registre
        evaluer(mode, scenarios, execution, fichier, config, registre, prompts, lambda *a, **k: faux,
                InMemorySaver(), contexte=contexte, attendre=lambda _: None)
        return lire_lignes(fichier)

    return avec


def test_les_20_scenarios_suivent_la_repartition_de_l_architecture(registre):
    scenarios = charger(SCENARIOS, registre).scenarios

    categories = [s.categorie for s in scenarios]
    assert [categories.count(c) for c in ("phishing", "web", "reseau", "multi", "sans_agent")] == [5, 5, 5, 3, 2]
    assert len({s.id for s in scenarios}) == 20
    for scenario in scenarios:
        attendus = scenario.agents_attendus
        if scenario.categorie == "multi":
            assert len(attendus) > 1, scenario.id
        else:
            assert attendus == ([] if scenario.categorie == "sans_agent" else [scenario.categorie]), scenario.id


def test_aucun_message_ne_souffle_la_reponse_et_chaque_valeur_sensible_y_figure(registre):
    for scenario in charger(SCENARIOS, registre).scenarios:
        assert not re.search(r"\b(phishing|hameçonnage|web|réseau|reseau|agent)\b", scenario.message, re.I), scenario.id
        assert all(valeur in scenario.message for valeur in scenario.valeurs_sensibles), scenario.id


def test_un_agent_inconnu_du_registre_est_refuse(registre, tmp_path):
    fichier = tmp_path / "s.yaml"
    fichier.write_text("execution: {pause_s: 0, attente_apres_erreur_s: 0, relances_max: 0}\n"
                       "scenarios: [{id: X, categorie: web, message: m, agents_attendus: [cloud]}]\n", encoding="utf-8")

    with pytest.raises(ConfigInvalide, match="cloud"):
        charger(fichier, registre)


def ligne(identifiant, categorie, attendus, obtenus):
    return {"id": identifiant, "categorie": categorie, "attendus": attendus, "obtenus": obtenus}


@pytest.mark.parametrize("attendus, obtenus, correct, oublies, en_trop", [
    (["web"], ["web"], 1, [], []),
    (["phishing", "reseau"], ["reseau", "phishing"], 1, [], []),  # l'ordre ne compte pas
    (["web"], ["web", "reseau"], 0, [], ["reseau"]),
    (["phishing", "reseau"], ["phishing"], 0, ["reseau"], []),
    ([], [], 1, [], []),
    ([], ["web"], 0, [], ["web"]),
])
def test_seule_la_liste_exacte_des_agents_est_correcte(attendus, obtenus, correct, oublies, en_trop):
    bilan = noter([ligne("X", "web", attendus, obtenus)])

    assert (bilan["corrects"], bilan["total"]) == (correct, 1)
    assert bilan["erreurs"] == ([] if correct else [{"id": "X", "oublies": oublies, "en_trop": en_trop}])


def test_le_bilan_detaille_par_categorie():
    bilan = noter([ligne("A", "web", ["web"], ["web"]), ligne("B", "web", ["web"], []),
                   ligne("C", "multi", ["web", "reseau"], ["reseau", "web"])])

    assert bilan["categories"] == {"web": [1, 2], "multi": [1, 1]}


def test_l_accord_compare_les_agents_de_deux_mesures():
    premiere = [ligne("A", "web", [], ["web"]), ligne("B", "web", [], ["web"]), ligne("C", "web", [], [])]
    seconde = [ligne("A", "web", [], ["web"]), ligne("B", "web", [], ["reseau"])]

    assert accord(premiere, seconde) == {"identiques": 1, "communs": 2, "differents": ["B"]}


def test_le_mode_routage_n_appelle_que_le_routeur(lancer):
    faux = FauxLLM([ANALYSE])

    (resultat,) = lancer(faux, [DEUX_AGENTS], mode="routage")

    assert [nom for nom, _ in faux.appels] == ["Decision"]
    assert (sorted(resultat["obtenus"]), resultat["type_demande"]) == (["phishing", "reseau"], "analyse")
    assert (resultat["envois"], resultat["fuites"]) == (1, 0)


@pytest.mark.parametrize("precision, envoyee", [("500 échecs en 2 minutes", "500 échecs en 2 minutes"),
                                                (None, "information non fournie")])
def test_a_une_question_le_script_envoie_la_precision_ou_continue_sans_repondre(lancer, precision, envoyee):
    faux = FauxLLM([ANALYSE], {"reseau": [besoin("Quel volume ?")]})

    (resultat,) = lancer(faux, [DEUX_AGENTS.model_copy(update={"precision": precision})])

    assert resultat["clarifications"] == [{"agent": "reseau", "questions": ["Quel volume ?"]}]
    assert envoyee in faux.appels_d_analyse("reseau")[-1]
    assert sorted(e["agent"] for e in resultat["enveloppes"]) == ["phishing", "reseau"]
    assert resultat["reponse"].endswith("réponse " + str(len(faux.appels)))
    assert resultat["fuites"] == 0 and resultat["envois"] == 5


def echec(erreur):
    def lever(_):
        raise erreur("panne")

    return lever


def test_apres_une_erreur_le_script_reprend_sans_rejouer_les_agents_reussis(lancer):
    faux = FauxLLM([ANALYSE], {"reseau": [echec(ModelRateLimitError)]})

    (resultat,) = lancer(faux, [DEUX_AGENTS])

    assert resultat["relances"] == 1
    assert [len(faux.appels_d_analyse(n)) for n in ("phishing", "reseau")] == [1, 2]


def test_un_scenario_qui_echoue_toujours_n_est_pas_ecrit_et_les_suivants_continuent(lancer):
    faux = FauxLLM([ANALYSE, SALUTATION], {"reseau": [echec(ModelTimeoutError)] * 3})

    resultats = lancer(faux, [DEUX_AGENTS, SALUT])

    assert [r["id"] for r in resultats] == ["S0"]


def test_un_quota_qui_persiste_arrete_tout_sans_ecrire_le_scenario(lancer):
    faux = FauxLLM([ANALYSE, SALUTATION], {"reseau": [echec(ModelRateLimitError)] * 3})

    with pytest.raises(LimiteDuFournisseur):
        lancer(faux, [DEUX_AGENTS, SALUT])

    assert [nom for nom, _ in faux.appels].count("Decision") == 1


def test_un_nouveau_lancement_saute_les_scenarios_deja_faits(lancer):
    lancer(FauxLLM([ANALYSE]), [DEUX_AGENTS], mode="routage")
    faux = FauxLLM([SALUTATION])

    resultats = lancer(faux, [DEUX_AGENTS, SALUT], mode="routage")

    assert [r["id"] for r in resultats] == ["M0", "S0"]
    assert [nom for nom, _ in faux.appels] == ["Decision"]


def test_des_scenarios_modifies_apres_une_mesure_sont_refuses(lancer):
    lancer(FauxLLM([ANALYSE]), [DEUX_AGENTS], mode="routage")

    with pytest.raises(ConfigInvalide, match="empreinte"):
        lancer(FauxLLM([ANALYSE]), [DEUX_AGENTS.model_copy(update={"message": "retouché"})], mode="routage")


def test_un_429_chez_le_routeur_est_repris_en_mode_routage(lancer):
    faux = FauxLLM([echec(ModelRateLimitError), ANALYSE])

    (resultat,) = lancer(faux, [DEUX_AGENTS], mode="routage")

    assert (resultat["relances"], sorted(resultat["obtenus"])) == (1, ["phishing", "reseau"])
    assert [nom for nom, _ in faux.appels] == ["Decision", "Decision"]


def test_le_resume_donne_le_taux_les_fuites_et_chaque_reponse(lancer):
    lignes = lancer(FauxLLM([ANALYSE]), [DEUX_AGENTS])

    texte = resumer("complet", lignes, ["M0"], "[référence retirée]", autre=[], abandons=[])

    assert "**Routage correct : 1 / 1** (liste exacte des agents)" in texte
    assert "valeurs sensibles en clair : 0" in texte and "Types de demande : analyse 1" in texte
    assert "## M0 (multi)" in texte and lignes[0]["reponse"] in texte


def test_le_titre_compte_sur_tous_les_scenarios_et_nomme_les_manquants():
    complete = {**ligne("A", "web", ["web"], ["web"]), "type_demande": "analyse", "envois": 1, "fuites": 0,
                "relances": 0}
    abandon = {"id": "B", "genre": "delai", "envois": 5, "fuites": 2, "relances": 3}

    texte = resumer("routage", [complete], ["A", "B", "C"], "[x]", autre=[], abandons=[abandon])

    assert "**Routage correct : 1 / 3**" in texte
    assert "Non mesurés : B, C" in texte
    assert "valeurs sensibles en clair : 2" in texte  # celles d'un scénario abandonné comptent aussi
    assert "Abandons : B (delai)" in texte


def test_un_abandon_est_garde_avec_ses_envois_et_ses_fuites(lancer, tmp_path):
    faux = FauxLLM([ANALYSE], {"reseau": [echec(ModelTimeoutError)] * 3})

    assert lancer(faux, [DEUX_AGENTS]) == []

    (abandon,) = [json.loads(l) for l in (tmp_path / "resultats_abandons.jsonl").read_text("utf-8").splitlines()]
    assert (abandon["id"], abandon["genre"], abandon["relances"]) == ("M0", "delai", 2)
    assert abandon["envois"] >= 4 and abandon["fuites"] == 0


def test_une_mesure_faite_avec_d_autres_consignes_ou_un_autre_modele_n_est_pas_melangee(lancer):
    lancer(FauxLLM([ANALYSE]), [DEUX_AGENTS], mode="routage")

    with pytest.raises(ConfigInvalide, match="contexte"):
        lancer(FauxLLM([SALUTATION]), [DEUX_AGENTS, SALUT], mode="routage", contexte="modele-b")


def test_un_scenario_ecrit_deux_fois_est_refuse(lancer, tmp_path):
    lancer(FauxLLM([ANALYSE]), [DEUX_AGENTS], mode="routage")
    fichier = tmp_path / "resultats.jsonl"
    fichier.write_text(fichier.read_text("utf-8") * 2, "utf-8")

    with pytest.raises(ConfigInvalide, match="2 fois"):
        lancer(FauxLLM([]), [DEUX_AGENTS], mode="routage")


def test_le_resume_compte_les_marqueurs_restes_dans_les_reponses(lancer):
    (resultat,) = lancer(FauxLLM([ANALYSE]), [DEUX_AGENTS])
    resultat["reponse"] = "Lien <URL_0> depuis 203.0.113.45 et <IP_3f9a1c>, balise <b> ignorée"

    texte = resumer("complet", [resultat], ["M0"], "[x]", autre=[], abandons=[])

    assert "Marqueurs non restaurés dans les réponses : 2 (M0)" in texte
