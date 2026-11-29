"""La règle d'état d'une conversation, sur un graphe réel avec un faux LLM."""

import threading
import time

from langchain_core.messages import HumanMessage

from app.api.flux import fin_de
from tests.faux import ANALYSE, FauxLLM, config_de, contenus


def abandonner_apres_le_premier_agent(graphe, libere):
    """Lit le flux jusqu'au 1er agent conclu puis le ferme, comme quand le client coupe."""
    parcours = graphe.stream({"messages": [HumanMessage("d1")]}, config_de(), stream_mode="updates", subgraphs=True)
    next(bloc for espace, bloc in parcours if not espace and "agent_phishing" in bloc)
    threading.Timer(0.2, libere.set).start()
    parcours.close()
    limite = time.monotonic() + 5
    while time.monotonic() < limite:
        taches = graphe.get_state(config_de()).tasks
        if taches and all(t.result is not None for t in taches):
            return
        time.sleep(0.05)


def test_un_traitement_abandonne_en_route_reste_a_relancer(construire):
    libere = threading.Event()
    faux = FauxLLM([ANALYSE], {"reseau": [lambda _: (libere.wait(10), {})[1]]})
    graphe = construire(faux)

    abandonner_apres_le_premier_agent(graphe, libere)

    assert fin_de(graphe, config_de())["etat"] == "a_relancer"
    etat = graphe.invoke(None, config_de())
    assert fin_de(graphe, config_de())["etat"] == "terminee"
    assert len(etat["messages"]) == 2 and len(contenus(faux, "texte")) == 1  # une seule synthèse
    assert sorted(a["agent"] for a in etat["analyses"]) == ["phishing", "reseau"]
    assert [len(faux.appels_d_analyse(n)) for n in ("phishing", "reseau")] == [1, 1]
