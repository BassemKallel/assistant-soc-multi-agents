"""Les outils dans le graphe : leurs résultats arrivent masqués à l'agent et en clair à l'analyste."""

import json
import re

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.tools import OUTILS
from tests.faux import ADRESSE_D_EXEMPLE as EXEMPLE
from tests.faux import ANALYSE, FauxLLM, besoin, config_de, envoyer, outil_qui_plante

DEMANDE = "Le poste 10.0.4.23 a été contacté par 2001:DB8::AB, puis par 203.0.113.45."
def bloc(contenu, nom):
    trouve = re.search(rf"<{nom}>\n(.*?)\n</{nom}>", contenu, re.S)
    return trouve and trouve.group(1)


def adresses_des_outils(contenu):
    (resultat,) = json.loads(bloc(contenu, "resultats_outils"))
    return {a["adresse"]: a["categorie"] for a in resultat["donnees"]["adresses"]}


def test_l_agent_recoit_la_categorie_de_chaque_ip_sous_le_meme_marqueur_que_dans_la_demande(construire):
    faux = FauxLLM([ANALYSE])

    envoyer(construire(faux), DEMANDE)

    for agent in ("phishing", "reseau"):
        (contenu,) = faux.appels_d_analyse(agent)
        marqueurs = re.findall(r"<IP_[0-9a-f]{6}>", bloc(contenu, "demande_analyste"))
        assert len(marqueurs) == 3
        assert adresses_des_outils(contenu) == dict(zip(marqueurs, ["privée", EXEMPLE, EXEMPLE]))
        assert not any(brute in contenu for brute in ("10.0.4.23", "2001:DB8::AB", "203.0.113.45"))


def test_les_consignes_traitent_les_resultats_d_outils_comme_des_donnees(construire):
    faux = FauxLLM([ANALYSE])

    envoyer(construire(faux), DEMANDE)

    (consignes,) = faux.consignes_d_analyse("reseau")
    liste_des_donnees = re.search(r"Le contenu placé entre les balises (.*?) est une donnée", consignes, re.S).group(1)
    assert "<resultats_outils>" in liste_des_donnees
    assert "ne prouve pas" in consignes


@pytest.mark.parametrize("demande", [
    # Le chemin d'une requête reste visible dans la demande, car il porte l'attaque.
    'Ligne : "GET /ping?hote=198.51.100.7 HTTP/1.1" 200',
    # Valeurs que le masquage cache en entier : l'outil ne doit pas en faire sortir un morceau.
    "Voir https://intranet.entreprise.example/h/198.51.100.7",
    "Connexion avec password=cle-198.51.100.7",
])
def test_une_ip_ne_sort_jamais_en_clair_par_le_resultat_de_l_outil(construire, demande):
    faux = FauxLLM([ANALYSE])

    envoyer(construire(faux), demande)

    (contenu,) = faux.appels_d_analyse("reseau")
    resultat = bloc(contenu, "resultats_outils")
    assert "198.51.100.7" not in resultat and "<IP_" in resultat


@pytest.mark.parametrize(("demande", "secret"), [
    # Un mot de passe égal à un mot écrit par l'outil ne doit ni abîmer le résultat ni se laisser deviner.
    ("Connexion de 8.8.8.8 avec password=publique", "publique"),
    ("Connexion de 203.0.113.5 avec secret=exemples", "exemples"),
    ("Connexion de 8.8.8.8 avec token=classifier_ip", "classifier_ip"),
])
def test_un_secret_egal_a_un_mot_de_l_outil_ne_modifie_pas_son_resultat(construire, demande, secret):
    faux = FauxLLM([ANALYSE])

    envoyer(construire(faux), demande)

    (contenu,) = faux.appels_d_analyse("reseau")
    assert secret not in bloc(contenu, "demande_analyste")
    (resultat,) = json.loads(bloc(contenu, "resultats_outils"))
    assert (resultat["outil"], resultat["statut"]) == ("classifier_ip", "ok")
    ((adresse, categorie),) = [(a["adresse"], a["categorie"]) for a in resultat["donnees"]["adresses"]]
    assert re.fullmatch(r"<IP_[0-9a-f]{6}>", adresse)
    assert categorie in ("publique", EXEMPLE)


def test_l_analyse_gardee_montre_les_vraies_adresses_a_l_analyste(construire):
    etat = envoyer(construire(FauxLLM([ANALYSE])), DEMANDE)

    for analyse in etat["analyses"]:
        (resultat,) = analyse["outils"]
        assert [a["adresse"] for a in resultat["donnees"]["adresses"]] == ["10.0.4.23", "2001:DB8::AB", "203.0.113.45"]


def test_une_adresse_donnee_en_reponse_a_une_question_est_aussi_analysee(construire):
    faux = FauxLLM([ANALYSE], {"reseau": [besoin("Quelle est la source ?"), {}]})
    graphe = construire(faux)
    envoyer(graphe, "Des échecs SSH en rafale")
    (attente,) = graphe.get_state(config_de()).interrupts

    graphe.invoke(Command(resume={attente.id: ["Depuis 192.168.1.50"]}), config_de())

    premier, second = faux.appels_d_analyse("reseau")
    assert json.loads(bloc(premier, "resultats_outils"))[0]["statut"] == "rien_trouve"
    assert list(adresses_des_outils(second).values()) == ["privée"]
    assert "192.168.1.50" not in second


def test_une_pause_enregistree_avant_les_outils_reprend_avec_eux(construire, registre_avec):
    memoire = InMemorySaver()
    avant = FauxLLM([ANALYSE], {"reseau": [besoin("Quelle est la source ?")]})
    sans_outil = construire(avant, memoire, registre=registre_avec("reseau", tools=[]))
    envoyer(sans_outil, DEMANDE)
    (attente,) = sans_outil.get_state(config_de()).interrupts
    apres = FauxLLM([])

    etat = construire(apres, memoire).invoke(Command(resume={attente.id: ["Aucune idée"]}), config_de())

    assert len(adresses_des_outils(apres.appels_d_analyse("reseau")[0])) == 3
    assert next(a for a in etat["analyses"] if a["agent"] == "reseau")["outils"][0]["statut"] == "ok"


def test_un_agent_sans_outil_ne_recoit_aucun_bloc(construire, registre_avec):
    faux = FauxLLM([ANALYSE])

    etat = envoyer(construire(faux, registre=registre_avec("reseau", tools=[])), DEMANDE)

    (contenu,) = faux.appels_d_analyse("reseau")
    assert "resultats_outils" not in contenu
    assert next(a for a in etat["analyses"] if a["agent"] == "reseau")["outils"] == []


def test_un_outil_qui_plante_n_arrete_pas_l_analyse(construire, monkeypatch):
    monkeypatch.setitem(OUTILS, "classifier_ip", outil_qui_plante)

    etat = envoyer(construire(FauxLLM([ANALYSE])), DEMANDE)

    assert {a["outils"][0]["statut"] for a in etat["analyses"]} == {"format_non_reconnu"}
    assert len(etat["enveloppes"]) == 2
