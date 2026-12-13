import pytest

from app.cli import attendre_les_reponses, converser, lire_demande
from tests.faux import ANALYSE, FauxLLM, besoin, config_de, envoyer


def saisir(monkeypatch, *lignes):
    """Remplace le clavier : rend les lignes une à une, puis la fin de l'entrée."""
    restantes = iter(lignes)

    def faux_input(_invite):
        try:
            return next(restantes)
        except StopIteration:
            raise EOFError from None

    monkeypatch.setattr("builtins.input", faux_input)


@pytest.mark.parametrize(
    ("lignes", "demande"),
    [
        (("Un log :", "ligne 1", "", "ignorée"), "Un log :\nligne 1"),
        (("",), ""),
        (("sans ligne vide finale",), "sans ligne vide finale"),
        ((), None),
    ],
)
def test_une_demande_s_arrete_a_la_ligne_vide_ou_a_la_fin_de_l_entree(monkeypatch, lignes, demande):
    saisir(monkeypatch, *lignes)

    assert lire_demande() == demande


def en_pause(construire):
    faux = FauxLLM([ANALYSE], {"phishing": [besoin("Question 1 ?", "Question 2 ?")]})
    graphe = construire(faux)
    envoyer(graphe, "Mail bizarre")
    return faux, graphe


def test_chaque_question_est_affichee_et_une_reponse_multiligne_reste_une_reponse(construire, monkeypatch, capsys):
    faux, graphe = en_pause(construire)
    saisir(monkeypatch, "ligne de log 1", "ligne de log 2", "", "")

    assert attendre_les_reponses(graphe, config_de()) is True

    affichage = capsys.readouterr().out
    assert "[phishing] Question 1/2 : Question 1 ?" in affichage
    assert "[phishing] Question 2/2 : Question 2 ?" in affichage
    second_appel = faux.appels_d_analyse("phishing")[1]
    assert "ligne de log 1\nligne de log 2" in second_appel and "information non fournie" in second_appel
    assert graphe.get_state(config_de()).interrupts == ()


def test_quitter_pendant_les_questions_garde_la_pause(construire, monkeypatch):
    faux, graphe = en_pause(construire)
    saisir(monkeypatch)

    assert attendre_les_reponses(graphe, config_de()) is False

    assert len(graphe.get_state(config_de()).interrupts) == 1
    assert len(faux.appels_d_analyse("phishing")) == 1


def test_une_conversation_rouverte_repose_d_abord_les_questions(construire, monkeypatch, capsys):
    faux, graphe = en_pause(construire)
    saisir(monkeypatch, "Objet : urgent", "", "exp@evil.example", "")

    converser(graphe, config_de())

    affichage = capsys.readouterr().out
    assert affichage.index("Question 1/2") < affichage.index("[routage : analyse")
    assert len(faux.appels_d_analyse("phishing")) == 2
    assert graphe.get_state(config_de()).interrupts == ()
