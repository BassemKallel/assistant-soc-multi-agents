"""API : routes, flux SSE, états d'une conversation et erreurs, avec TestClient et un faux LLM."""

import json
import logging
import re
import sqlite3
import threading
import time
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import httpx2
import pytest
import uvicorn
from fastapi.testclient import TestClient
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.exceptions import ModelAPIError, ModelRateLimitError, ModelTimeoutError, OutputParserException
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver

from app.agents.registre import charger_registre
from app.api.app import creer_app
from app.api.erreurs import type_erreur
from app.core.fichiers import lire_yaml
from app.graph.prompts import Prompts
from tests.faux import ANALYSE, SALUTATION, FauxLLM, besoin

QUESTION = "Quel est le contenu du message suspect ?"


@pytest.fixture
def application(charger_config, tmp_path):
    """L'API réelle avec un faux LLM ; les conversations vont dans un fichier temporaire."""
    config = charger_config().model_copy(update={"sqlite_chemin": tmp_path / "conversations.sqlite"})
    prompts = lire_yaml(config.fichier_orchestrateur, Prompts)

    def creer(faux, memoire=None, base=None):
        faux.registre = charger_registre(config.dossier_agents)
        reglee = config.model_copy(update={"sqlite_chemin": base}) if base else config
        return creer_app(reglee, faux.registre, prompts, lambda *a, **k: faux, memoire or InMemorySaver())

    return creer


@pytest.fixture
def client(application):
    return lambda faux, memoire=None, base=None: TestClient(application(faux, memoire, base),
                                                           base_url="http://localhost")


def lire_flux(reponse) -> list[tuple[str, dict]]:
    """Les événements SSE d'une réponse, sans les commentaires de maintien."""
    assert reponse.status_code == 200, reponse.text
    assert reponse.headers["content-type"].startswith("text/event-stream")
    evenements = []
    for paquet in reponse.text.split("\n\n"):
        champs = dict(ligne.split(": ", 1) for ligne in paquet.splitlines() if not ligne.startswith(":"))
        if champs:
            evenements.append((champs["event"], json.loads(champs["data"])))
    return evenements


def ouvrir(api) -> str:
    return api.post("/conversations").json()["id"]


def envoyer(api, conversation, contenu="Mail bizarre"):
    return lire_flux(api.post(f"/conversations/{conversation}/messages", json={"contenu": contenu}))


def reprendre(api, conversation, reponses):
    return lire_flux(api.post(f"/conversations/{conversation}/resume", json={"reponses": reponses}))


def test_un_parcours_avec_pause_puis_reprise_passe_par_le_flux(client):
    api = client(FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION)]}))
    conversation = ouvrir(api)

    premier = envoyer(api, conversation)

    assert [nom for nom, _ in premier] == ["routage", "agent", "fin"]
    assert premier[0][1] == {"type_demande": "analyse", "agents": ["phishing", "reseau"]}
    assert premier[1][1] == {"agent": "reseau", "statut": "termine", "gravite": "elevee", "confiance": 0.8}
    fin = premier[-1][1]
    (question,) = fin["questions"]
    assert (fin["etat"], question["agent"], question["questions"]) == ("questions", "phishing", [QUESTION])

    second = reprendre(api, conversation, {question["id"]: ["Un lien joint"]})

    assert [nom for nom, _ in second] == ["agent", "reponse", "fin"]  # reseau, rejoué du cache, n'est pas réannoncé
    assert second[0][1]["agent"] == "phishing"
    assert second[1][1]["contenu"].startswith("réponse ")
    assert second[2][1] == {"etat": "terminee", "questions": []}


def test_les_conversations_se_listent_et_se_relisent_avec_leur_titre(client):
    api = client(FauxLLM([SALUTATION]))
    creation = api.post("/conversations")
    ancienne, recente = creation.json()["id"], ouvrir(api)

    envoyer(api, ancienne, "  Bonjour,\n\n  peux-tu m'aider à analyser des journaux d'authentification très longs ?  ")

    assert creation.status_code == 201 and creation.json()["titre"] is None
    liste = api.get("/conversations").json()
    assert [c["id"] for c in liste] == [recente, ancienne]
    titre = "Bonjour, peux-tu m'aider à analyser des journaux d'authentif"  # 60 caractères, sur une ligne
    assert liste[1]["titre"] == titre
    detail = api.get(f"/conversations/{ancienne}").json()
    assert (detail["titre"], detail["etat"], detail["questions"]) == (titre, "terminee", [])
    assert [m["role"] for m in detail["messages"]] == ["analyste", "assistant"]
    assert detail["messages"][0]["contenu"].startswith("Bonjour,")


def test_le_titre_garde_le_premier_message(client):
    api = client(FauxLLM([SALUTATION, SALUTATION]))
    conversation = ouvrir(api)

    envoyer(api, conversation, "Premier")
    envoyer(api, conversation, "Second")

    assert api.get(f"/conversations/{conversation}").json()["titre"] == "Premier"


@pytest.mark.parametrize("methode, chemin, corps", [
    ("get", "/conversations/inconnue", None),
    ("post", "/conversations/inconnue/messages", {"contenu": "x"}),
    ("post", "/conversations/inconnue/resume", {"reponses": {"a": []}}),
    ("post", "/conversations/inconnue/relancer", None),
])
def test_une_conversation_inconnue_donne_404(client, methode, chemin, corps):
    api = client(FauxLLM([]))

    assert api.request(methode, chemin, json=corps).status_code == 404


def refus(api, chemin, corps=None):
    reponse = api.post(chemin, json=corps)
    return reponse.status_code, reponse.json()["detail"]


def test_chaque_etat_n_autorise_que_son_action(client):
    api = client(FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION)]}))
    conversation = ouvrir(api)
    base = f"/conversations/{conversation}"
    reprise = {"reponses": {"a": []}}

    assert refus(api, f"{base}/resume", reprise) == (409, {"etat": "terminee"})
    assert refus(api, f"{base}/relancer") == (409, {"etat": "terminee"})
    envoyer(api, conversation)
    assert refus(api, f"{base}/messages", {"contenu": "autre"}) == (409, {"etat": "questions"})
    assert refus(api, f"{base}/relancer") == (409, {"etat": "questions"})
    detail = api.get(base).json()
    assert detail["etat"] == "questions"
    assert [q["questions"] for q in detail["questions"]] == [[QUESTION]]


def test_pendant_un_traitement_la_conversation_est_en_cours_et_refuse_un_second_envoi(client):
    vus = []

    def observer(_):
        vus.append(api.get(f"/conversations/{conversation}").json()["etat"])
        vus.append(refus(api, f"/conversations/{conversation}/messages", {"contenu": "doublon"}))
        return {}

    api = client(FauxLLM([ANALYSE, SALUTATION], {"reseau": [observer]}))
    conversation = ouvrir(api)

    envoyer(api, conversation)

    assert vus == ["en_cours", (409, {"etat": "en_cours"})]
    assert envoyer(api, conversation, "merci")[-1][1]["etat"] == "terminee"  # le verrou est rendu


@pytest.mark.parametrize("corps", [{"contenu": "   "}, {"contenu": 5}, {}, {"contenu": "x", "role": "systeme"}])
def test_un_message_invalide_donne_422(client, corps):
    api = client(FauxLLM([]))

    assert api.post(f"/conversations/{ouvrir(api)}/messages", json=corps).status_code == 422


@pytest.mark.parametrize("reponses", [
    "texte", [], {}, {"inconnu": ["x"]}, {"QUESTION": "pas une liste"}, {"QUESTION": ["a", "en trop"]},
    {"QUESTION": [{"objet": 1}]}, {"QUESTION": ["a"], "inconnu": []},
])
def test_un_corps_de_reprise_invalide_donne_422_et_laisse_la_pause(client, reponses):
    api = client(FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION)]}))
    conversation = ouvrir(api)
    identifiant = envoyer(api, conversation)[-1][1]["questions"][0]["id"]
    if isinstance(reponses, dict):
        reponses = {identifiant if cle == "QUESTION" else cle: v for cle, v in reponses.items()}

    assert api.post(f"/conversations/{conversation}/resume", json={"reponses": reponses}).status_code == 422

    assert api.get(f"/conversations/{conversation}").json()["etat"] == "questions"


@pytest.mark.parametrize("reponses", [[], [""], [None], ["   "]])
def test_continuer_sans_repondre_vaut_information_non_fournie(client, reponses):
    faux = FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION)]})
    api = client(faux)
    conversation = ouvrir(api)
    identifiant = envoyer(api, conversation)[-1][1]["questions"][0]["id"]

    evenements = reprendre(api, conversation, {identifiant: reponses})

    assert evenements[-1][1]["etat"] == "terminee"
    assert "information non fournie" in faux.appels_d_analyse("phishing")[-1]
    assert evenements[-2][1]["contenu"].startswith("> ⚠️ **Analyse incomplète (phishing)**")


def test_une_reprise_partielle_laisse_l_autre_pause(client):
    api = client(FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION)], "reseau": [besoin("Quel log ?")]}))
    conversation = ouvrir(api)
    questions = envoyer(api, conversation)[-1][1]["questions"]
    assert [q["agent"] for q in questions] == ["phishing", "reseau"]

    fin = reprendre(api, conversation, {questions[1]["id"]: ["500 échecs"]})[-1][1]

    assert (fin["etat"], [q["agent"] for q in fin["questions"]]) == ("questions", ["phishing"])


SENSIBLE = "secret-203.0.113.45"


def echec(erreur):
    """Une réponse prévue du faux LLM qui lève `erreur`, dont le texte cite une donnée."""

    def lever(_):
        raise erreur(SENSIBLE)

    return lever


def analyses_gardees(memoire, conversation):
    point = memoire.get_tuple({"configurable": {"thread_id": conversation}})
    return sorted(a["agent"] for a in point.checkpoint["channel_values"].get("analyses", []))


@pytest.mark.parametrize("erreur, attendu", [
    (ModelRateLimitError, "quota"),
    (ModelTimeoutError, "delai"),
    (httpx.ReadTimeout, "delai"),
    (httpx2.ReadTimeout, "delai"),  # celui du client Gemini
    (httpx2.RemoteProtocolError, "fournisseur"),
    (TimeoutError, "delai"),
    (ModelAPIError, "fournisseur"),
    (httpx.ConnectError, "fournisseur"),
    (OutputParserException, "fournisseur"),  # sortie refusée à toutes les tentatives
    (RuntimeError, "interne"),
])
def test_une_erreur_est_classee_sans_rien_dire_de_son_contenu(client, caplog, erreur, attendu):
    caplog.set_level(logging.DEBUG, logger="assistant_soc")
    api = client(FauxLLM([ANALYSE], {"reseau": [echec(erreur), echec(erreur)]}))
    conversation = ouvrir(api)

    evenements = envoyer(api, conversation, f"Mail bizarre de {SENSIBLE}")

    (nom_erreur, details), (nom_fin, fin) = evenements[-2:]
    assert (nom_erreur, nom_fin) == ("erreur", "fin")
    assert details["type"] == attendu and details["message"]
    assert fin == {"etat": "a_relancer", "questions": []}
    assert SENSIBLE not in json.dumps(evenements)
    lignes = [json.loads(r.getMessage()) for r in caplog.records if r.name == "assistant_soc"]
    assert [(l["type"], l["exception"]) for l in lignes if l["evenement"] == "erreur"] == [(attendu, erreur.__name__)]
    assert SENSIBLE not in caplog.text and "Mail bizarre" not in caplog.text


def test_un_traitement_est_journalise_en_metadonnees(client, caplog):
    caplog.set_level(logging.INFO, logger="assistant_soc")
    api = client(FauxLLM([ANALYSE]))
    conversation = ouvrir(api)

    envoyer(api, conversation, f"Mail bizarre de {SENSIBLE}")

    (ligne,) = [json.loads(r.getMessage()) for r in caplog.records if r.name == "assistant_soc"]
    assert ligne.pop("duree_ms") >= 0
    assert ligne == {"evenement": "traitement", "conversation": conversation, "action": "message", "etat": "terminee",
                     "agents": ["phishing", "reseau"], "statuts": {"phishing": "termine", "reseau": "termine"}}


def test_apres_un_429_la_relance_termine_sans_analyse_perdue_ni_doublee(client):
    memoire = InMemorySaver()
    faux = FauxLLM([ANALYSE], {"reseau": [echec(ModelRateLimitError)]})
    api = client(faux, memoire)
    conversation = ouvrir(api)
    base = f"/conversations/{conversation}"
    envoyer(api, conversation)
    assert api.get(base).json()["etat"] == "a_relancer"
    assert refus(api, f"{base}/messages", {"contenu": "autre"}) == (409, {"etat": "a_relancer"})

    evenements = lire_flux(api.post(f"{base}/relancer"))

    assert [nom for nom, _ in evenements] == ["agent", "reponse", "fin"]
    assert evenements[0][1]["agent"] == "reseau" and evenements[-1][1]["etat"] == "terminee"
    assert len(faux.appels_d_analyse("phishing")) == 1
    assert analyses_gardees(memoire, conversation) == ["phishing", "reseau"]


def test_apres_un_echec_en_reprise_la_relance_garde_la_reponse_deja_envoyee(client):
    faux = FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION), echec(ModelRateLimitError)]})
    api = client(faux)
    conversation = ouvrir(api)
    base = f"/conversations/{conversation}"
    identifiant = envoyer(api, conversation)[-1][1]["questions"][0]["id"]

    evenements = reprendre(api, conversation, {identifiant: ["Réponse A"]})

    assert evenements[-1][1] == {"etat": "a_relancer", "questions": []}
    assert api.get(base).json()["questions"] == []
    assert refus(api, f"{base}/resume", {"reponses": {identifiant: ["Réponse B"]}}) == (409, {"etat": "a_relancer"})
    assert lire_flux(api.post(f"{base}/relancer"))[-1][1]["etat"] == "terminee"
    assert "Réponse A" in faux.appels_d_analyse("phishing")[-1]


def test_apres_une_relance_l_autre_question_reste_posee(client):
    faux = FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION)],
                               "reseau": [besoin("Quel log ?"), echec(ModelRateLimitError)]})
    api = client(faux)
    conversation = ouvrir(api)
    questions = envoyer(api, conversation)[-1][1]["questions"]
    reprendre(api, conversation, {questions[1]["id"]: ["500 échecs"]})

    fin = lire_flux(api.post(f"/conversations/{conversation}/relancer"))[-1][1]

    assert (fin["etat"], [q["agent"] for q in fin["questions"]]) == ("questions", ["phishing"])


@pytest.mark.parametrize("scenario, etat_attendu, suite", [
    ({"phishing": [besoin(QUESTION)]}, "questions", "resume"),
    ({"reseau": [echec(ModelRateLimitError)]}, "a_relancer", "relancer"),
])
def test_une_conversation_rouverte_depuis_sqlite_reprend_ou_elle_en_etait(
        client, tmp_path, scenario, etat_attendu, suite):
    fichier = str(tmp_path / "points.sqlite")

    def avec_sqlite(faux, action):
        with SqliteSaver.from_conn_string(fichier) as memoire:
            memoire.serde = JsonPlusSerializer(allowed_msgpack_modules=None)
            return action(client(faux, memoire))

    def commencer(api):
        conversation = ouvrir(api)
        envoyer(api, conversation)
        return conversation

    conversation = avec_sqlite(FauxLLM([ANALYSE], scenario), commencer)

    def terminer(api):
        detail = api.get(f"/conversations/{conversation}").json()
        corps = {"reponses": {q["id"]: [] for q in detail["questions"]}} if suite == "resume" else None
        return detail, lire_flux(api.post(f"/conversations/{conversation}/{suite}", json=corps))

    detail, evenements = avec_sqlite(FauxLLM([]), terminer)

    assert detail["etat"] == etat_attendu
    assert [q["questions"] for q in detail["questions"]] == ([[QUESTION]] if suite == "resume" else [])
    assert evenements[-1][1]["etat"] == "terminee"


def test_un_autre_en_tete_host_est_refuse(client):
    api = client(FauxLLM([]))

    assert api.get("/conversations", headers={"host": "pirate.example"}).status_code == 400


@pytest.mark.parametrize("origine, autorisee", [("http://localhost:5173", True), ("http://127.0.0.1:5173", True),
                                              ("http://pirate.example", False)])
def test_seules_les_origines_de_la_config_sont_autorisees(client, origine, autorisee):
    api = client(FauxLLM([]))

    reponse = api.options("/conversations", headers={"origin": origine, "access-control-request-method": "POST",
                                                    "access-control-request-headers": "content-type"})

    assert (reponse.headers.get("access-control-allow-origin") == origine) is autorisee


@contextmanager
def serveur_reel(app):
    """L'application derrière uvicorn : seul un vrai serveur voit un client couper la connexion."""
    serveur = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    fil = threading.Thread(target=serveur.run, daemon=True)
    fil.start()
    attendre(lambda: serveur.started)
    port = serveur.servers[0].sockets[0].getsockname()[1]
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=10) as api:
            yield api
    finally:
        serveur.should_exit = True
        fil.join(timeout=5)


def attendre(condition, delai=5.0):
    limite = time.monotonic() + delai
    while not condition():
        assert time.monotonic() < limite, "condition jamais remplie"
        time.sleep(0.02)


def test_si_le_client_coupe_le_traitement_va_au_bout_sans_double_lancement(application):
    libere = threading.Event()
    faux = FauxLLM([ANALYSE], {"reseau": [lambda _: (libere.wait(10), {})[1]]})

    with serveur_reel(application(faux)) as api:
        conversation = ouvrir(api)
        base = f"/conversations/{conversation}"
        with api.stream("POST", f"{base}/messages", json={"contenu": "d1"}) as reponse:
            next(ligne for ligne in reponse.iter_lines() if ligne.startswith("event: "))
        time.sleep(0.5)  # le temps que le serveur voie la coupure

        assert api.get(base).json()["etat"] == "en_cours"
        assert refus(api, f"{base}/relancer") == (409, {"etat": "en_cours"})
        libere.set()
        attendre(lambda: api.get(base).json()["etat"] != "en_cours")

        detail = api.get(base).json()
    assert (detail["etat"], len(detail["messages"])) == ("terminee", 2)
    assert [len(faux.appels_d_analyse(n)) for n in ("phishing", "reseau")] == [1, 1]


def test_apres_un_echec_de_la_synthese_la_relance_ne_refait_qu_elle(client):
    memoire = InMemorySaver()
    faux = FauxLLM([ANALYSE], pannes_texte=[echec(ModelRateLimitError)])
    api = client(faux, memoire)
    conversation = ouvrir(api)
    assert envoyer(api, conversation)[-1][1]["etat"] == "a_relancer"

    evenements = lire_flux(api.post(f"/conversations/{conversation}/relancer"))

    assert [nom for nom, _ in evenements] == ["reponse", "fin"]
    assert [len(faux.appels_d_analyse(n)) for n in ("phishing", "reseau")] == [1, 1]
    assert analyses_gardees(memoire, conversation) == ["phishing", "reseau"]
    assert len(api.get(f"/conversations/{conversation}").json()["messages"]) == 2


def test_un_agent_qui_reussit_apres_l_echec_d_un_autre_est_annonce_une_seule_fois(client):
    def lent(_):
        time.sleep(0.3)
        return {}

    api = client(FauxLLM([ANALYSE], {"reseau": [echec(ModelRateLimitError)], "phishing": [lent]}))
    conversation = ouvrir(api)

    premier = envoyer(api, conversation)
    second = lire_flux(api.post(f"/conversations/{conversation}/relancer"))

    assert [nom for nom, _ in premier] == ["routage", "agent", "erreur", "fin"]
    assert premier[1][1]["agent"] == "phishing"
    assert [d["agent"] for nom, d in second if nom == "agent"] == ["reseau"]


def test_un_echec_en_reprise_ne_reannonce_pas_les_agents_deja_conclus(client):
    api = client(FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION), echec(ModelRateLimitError)]}))
    conversation = ouvrir(api)
    identifiant = envoyer(api, conversation)[-1][1]["questions"][0]["id"]

    assert [nom for nom, _ in reprendre(api, conversation, {identifiant: ["x"]})] == ["erreur", "fin"]


def test_un_serveur_arrete_pendant_une_reprise_demande_une_relance(client, tmp_path):
    base, copie = tmp_path / "base.sqlite", tmp_path / "copie.sqlite"
    atteint, libere = threading.Event(), threading.Event()

    def bloquer(_):
        atteint.set()
        libere.wait(10)
        return {}

    with SqliteSaver.from_conn_string(str(base)) as memoire:
        api = client(FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION), bloquer]}), memoire, base)
        conversation = ouvrir(api)
        identifiant = envoyer(api, conversation)[-1][1]["questions"][0]["id"]
        fil = threading.Thread(target=reprendre, args=(api, conversation, {identifiant: ["Réponse A"]}))
        fil.start()
        assert atteint.wait(5)
        # Ce que le disque garderait si le serveur s'arrêtait maintenant.
        with closing(sqlite3.connect(base)) as source, closing(sqlite3.connect(copie)) as cible:
            source.backup(cible)
        libere.set()
        fil.join(timeout=10)

    faux = FauxLLM([])
    with SqliteSaver.from_conn_string(str(copie)) as memoire:
        redemarre = client(faux, memoire, copie)
        chemin = f"/conversations/{conversation}"
        detail = redemarre.get(chemin).json()
        assert (detail["etat"], detail["questions"]) == ("a_relancer", [])
        assert refus(redemarre, f"{chemin}/resume", {"reponses": {identifiant: ["Réponse B"]}}) == (
            409, {"etat": "a_relancer"})
        assert lire_flux(redemarre.post(f"{chemin}/relancer"))[-1][1]["etat"] == "terminee"
    assert "Réponse A" in faux.appels_d_analyse("phishing")[-1]


@pytest.mark.parametrize("chemin, corps", [
    ("messages", '{"contenu": "journal-confidentiel \\ud800"}'),
    ("resume", '{"reponses": {"QUESTION": ["journal-confidentiel \\ud800"]}}'),
    ("resume", '{"reponses": {"journal-confidentiel \\ud800": []}}'),
])
def test_un_texte_impossible_a_encoder_est_refuse_sans_etre_repete(client, caplog, capfd, chemin, corps):
    api = client(FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION)]}))
    conversation = ouvrir(api)
    if chemin == "resume":
        corps = corps.replace("QUESTION", envoyer(api, conversation)[-1][1]["questions"][0]["id"])

    reponse = api.post(f"/conversations/{conversation}/{chemin}", content=corps.encode(),
                       headers={"content-type": "application/json"})

    assert reponse.status_code == 422
    sorties = capfd.readouterr()
    assert "journal-confidentiel" not in reponse.text + caplog.text + sorties.out + sorties.err


def test_si_l_etat_final_est_illisible_le_flux_signale_une_erreur(client, monkeypatch):
    def panne(*_):
        raise RuntimeError(SENSIBLE)

    monkeypatch.setattr("app.api.traitement.fin_de", panne)
    api = client(FauxLLM([SALUTATION]))

    evenements = envoyer(api, ouvrir(api))

    assert evenements[-1][0] == "erreur" and evenements[-1][1]["type"] == "interne"
    assert SENSIBLE not in json.dumps(evenements)


def test_un_vrai_delai_du_client_gemini_est_classe_delai():
    """Le vrai client, contre un serveur local muet : le type levé dépend de sa bibliothèque HTTP."""

    class Muet(BaseHTTPRequestHandler):
        def do_POST(self):
            time.sleep(2)

        def log_message(self, *_):
            pass

    serveur = ThreadingHTTPServer(("127.0.0.1", 0), Muet)
    serveur.daemon_threads = True
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    llm = ChatGoogleGenerativeAI(model="modele-fictif", api_key="cle-fictive", timeout=0.5, max_retries=1,
                                 base_url=f"http://127.0.0.1:{serveur.server_port}")
    try:
        with pytest.raises(Exception) as erreur:
            llm.invoke("test")
    finally:
        serveur.shutdown()

    assert type_erreur(erreur.value) == "delai"


def test_le_detail_rend_les_analyses_avec_les_precisions_meme_apres_une_pause(client):
    faux = FauxLLM([ANALYSE], {"phishing": [besoin(QUESTION), {"constats": ["Lien suspect"]}]})
    api = client(faux)
    conversation = ouvrir(api)
    chemin = f"/conversations/{conversation}"
    assert api.get(chemin).json()["analyses"] == []
    identifiant = envoyer(api, conversation, "Mail bizarre")[-1][1]["questions"][0]["id"]

    assert [a["agent"] for a in api.get(chemin).json()["analyses"]] == ["reseau"]  # déjà conclue, pendant la pause
    reprendre(api, conversation, {identifiant: ["Un lien joint"]})

    analyses = {a["agent"]: a for a in api.get(chemin).json()["analyses"]}
    assert set(analyses) == {"phishing", "reseau"}
    phishing = analyses["phishing"]
    assert (phishing["tache"], phishing["demande"]) == ("Analyser l'e-mail", "Mail bizarre")
    assert phishing["precisions"] == [{"question": QUESTION, "reponse": "Un lien joint"}]
    assert phishing["enveloppe"]["constats"] == ["Lien suspect"]


def test_le_detail_donne_les_secrets_reconnus_que_les_reponses_peuvent_recopier(client):
    def recopie(contenu):
        # Un modèle qui désobéit et cite le marqueur d'un secret : la restauration remet la vraie valeur.
        return {"constats": [f"Mot de passe {marqueur}" for marqueur in re.findall(r"<SECRET_[0-9a-f]{6}>", contenu)]}

    api = client(FauxLLM([ANALYSE], {"reseau": [recopie]}, echo=True))
    chemin = f"/conversations/{ouvrir(api)}"
    assert api.get(chemin).json()["secrets"] == []

    envoyer(api, chemin.rsplit("/", 1)[1], "Connexion avec password=Abc123! depuis 10.0.0.1")
    detail = api.get(chemin).json()

    assert detail["secrets"] == ["Abc123!"]  # ni l'IP ni les autres valeurs masquées
    assert "Abc123!" in detail["messages"][-1]["contenu"]
    assert ["Mot de passe Abc123!"] in [a["enveloppe"]["constats"] for a in detail["analyses"]]
