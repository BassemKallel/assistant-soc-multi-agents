"""Branchement du masquage dans le graphe : rien de brut ne part au LLM, tout revient à l'analyste."""

import re

import pytest

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from tests.faux import ANALYSE, SALUTATION, FauxLLM, besoin, config_de, enveloppe_de, envoyer

DEMANDE = ("Alerte depuis 203.0.113.45 sur https://intranet.entreprise.example/login, "
           "compte alice@entreprise.example, password=Abc123!")
REPONSE_ANALYSTE = "Elle venait de 10.9.8.7"
BRUTS = ["203.0.113.45", "intranet.entreprise.example", "alice@entreprise.example", "Abc123!", "10.9.8.7"]


def marqueurs_ip(contenu):
    return re.findall(r"<IP_[0-9a-f]{6}>", contenu)


def question_avec_marqueur(contenu):
    return besoin(f"Quel mail vient de {marqueurs_ip(contenu)[0]} ?")


def constat_avec_marqueurs(contenu):
    return {"constats": [f"Origine {m}" for m in marqueurs_ip(contenu)]}


def faux_en_pause(decisions=(ANALYSE,)):
    return FauxLLM(list(decisions), {"phishing": [question_avec_marqueur, constat_avec_marqueurs]}, echo=True)


def envoyes_au_llm(faux):
    return [message.content for _, messages in faux.appels for message in messages]


def derouler(graphe):
    """Demande, pause, réponse de l'analyste ; rend les questions montrées et l'état final."""
    envoyer(graphe, DEMANDE)
    (attente,) = graphe.get_state(config_de()).interrupts
    etat = graphe.invoke(Command(resume={attente.id: [REPONSE_ANALYSTE]}), config_de())
    return attente.value["questions"], etat


def test_aucune_valeur_brute_ne_part_au_llm_pendant_toute_une_conversation(construire):
    faux = faux_en_pause([ANALYSE, SALUTATION])
    graphe = construire(faux)

    derouler(graphe)
    envoyer(graphe, "Merci, rappelle-moi l'IP 203.0.113.45")  # réponse directe, avec l'historique

    envois = envoyes_au_llm(faux)
    assert [brut for brut in BRUTS if any(brut in e for e in envois)] == []
    assert [n for n, _ in faux.appels].count("Decision") == 2
    assert any("<precisions_analyste>" in e for e in envois) and any("<historique>" in e for e in envois)


def test_questions_enveloppes_et_reponse_montrent_les_vraies_valeurs(construire):
    graphe = construire(faux_en_pause())

    questions, etat = derouler(graphe)

    assert questions == ["Quel mail vient de 203.0.113.45 ?"]
    phishing = enveloppe_de(etat, "phishing")
    assert "Origine 10.9.8.7" in phishing["constats"]
    reponse = etat["messages"][-1].content
    assert "203.0.113.45" in reponse and "Abc123!" in reponse and not re.search(r"(IP|EMAIL|URL|SECRET)_[0-9a-f]{6}", reponse)
    assert etat["messages"][0].content == DEMANDE


def test_la_meme_valeur_garde_son_marqueur_apres_une_reprise_differee_en_mode_strict(construire):
    with SqliteSaver.from_conn_string(":memory:") as memoire:
        memoire.serde = JsonPlusSerializer(allowed_msgpack_modules=None)
        premier = faux_en_pause()
        envoyer(construire(premier, memoire), DEMANDE)

        plus_tard = FauxLLM([], echo=True)
        graphe = construire(plus_tard, memoire)
        (attente,) = graphe.get_state(config_de()).interrupts
        graphe.invoke(Command(resume={attente.id: [REPONSE_ANALYSTE]}), config_de())

    avant, apres = premier.appels_d_analyse("phishing")[0], plus_tard.appels_d_analyse("phishing")[0]
    assert marqueurs_ip(avant)[0] in marqueurs_ip(apres)


def test_deux_conversations_ont_des_marqueurs_differents(construire):
    faux = FauxLLM([SALUTATION, SALUTATION], echo=True)
    graphe = construire(faux)

    envoyer(graphe, "IP 203.0.113.45", "a")
    envoyer(graphe, "IP 203.0.113.45", "b")

    premiere, seconde = (messages[-1].content for n, messages in faux.appels if n == "Decision")
    assert marqueurs_ip(premiere) != marqueurs_ip(seconde)


def test_chaque_prompt_systeme_demande_de_recopier_les_marqueurs(construire):
    faux = faux_en_pause([ANALYSE, SALUTATION])
    graphe = construire(faux)

    derouler(graphe)
    envoyer(graphe, "Merci")

    systemes = [messages[0].content for _, messages in faux.appels]
    assert len(systemes) >= 6 and all("recopie-les à l'identique" in s for s in systemes)


def test_une_sortie_d_agent_refusee_est_relancee_une_fois(construire):
    refusee = {"statut": "termine", "gravite": None, "confiance": None}
    faux = FauxLLM([ANALYSE], {"phishing": [refusee]})

    envoyer(construire(faux), DEMANDE)

    assert len(faux.appels_d_analyse("phishing")) == 2


def reformule_le_secret_sans_son_libelle(contenu):
    marqueur = re.search(r"<SECRET_[0-9a-f]{6}>", contenu).group()
    return {"constats": [f"Le compte de test utilisait le mot de passe {marqueur}."]}


def test_un_secret_reformule_sans_son_libelle_ne_repart_pas_en_clair(construire):
    # Vu en preuve réelle : l'enveloppe restaurée perd « password= », puis part vers la synthèse.
    faux = FauxLLM([ANALYSE, SALUTATION], {"phishing": [reformule_le_secret_sans_son_libelle]}, echo=True)
    graphe = construire(faux)

    envoyer(graphe, DEMANDE)
    envoyer(graphe, "Merci")  # l'historique contient la réponse restaurée

    assert [e for e in envoyes_au_llm(faux) if "Abc123!" in e] == []


@pytest.mark.parametrize("separateur", ["\n", "\\"])
def test_un_secret_reformule_apres_un_saut_de_ligne_ou_avec_une_barre_ne_repart_pas(construire, separateur):
    secret = f"Ab{separateur}cd1234" if separateur == "\\" else "Abcd1234"
    avant = "" if separateur == "\\" else separateur

    def reformule(contenu):
        marqueur = re.search(r"<SECRET_[0-9a-f]{6}>", contenu).group()
        return {"constats": [f"Mot utilisé :{avant}{marqueur}"]}

    faux = FauxLLM([ANALYSE], {"phishing": [reformule]}, echo=True)

    envoyer(construire(faux), f"password={secret}")

    assert [e for e in envoyes_au_llm(faux) if "cd1234" in e] == []


def test_la_reponse_directe_est_restauree(construire):
    etat = envoyer(construire(FauxLLM([SALUTATION], echo=True)), "IP 203.0.113.45")

    assert "203.0.113.45" in etat["messages"][-1].content


def test_aucune_valeur_brute_ne_repart_avec_les_analyses_precedentes(construire):
    faux = faux_en_pause([ANALYSE, ANALYSE])
    graphe = construire(faux)

    derouler(graphe)
    envoyer(graphe, "Et maintenant ?")

    envois = envoyes_au_llm(faux)
    assert any("<analyses_precedentes>" in e for e in envois)
    assert [brut for brut in BRUTS if any(brut in e for e in envois)] == []
