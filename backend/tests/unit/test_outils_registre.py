import logging

from app.core.config import ConfigOutils
from app.tools import OUTILS, executer

PARAMETRES = ConfigOutils(entrees_max=50)


def test_les_outils_demandes_s_executent_dans_l_ordre_et_aucun_autre():
    assert [r.outil for r in executer(["classifier_ip"], "depuis 10.0.0.1", PARAMETRES)] == ["classifier_ip"]
    assert executer([], "depuis 10.0.0.1", PARAMETRES) == []


def test_un_outil_qui_plante_ne_remonte_pas_et_le_journal_ne_cite_aucune_donnee(monkeypatch, caplog):
    def casse(texte, parametres):
        raise RuntimeError(f"texte reçu : {texte}")

    monkeypatch.setitem(OUTILS, "casse", casse)

    with caplog.at_level(logging.ERROR, logger="assistant_soc"):
        resultats = executer(["casse", "classifier_ip"], "secret-de-test 10.0.0.1", PARAMETRES)

    assert [(r.outil, r.statut) for r in resultats] == [("casse", "format_non_reconnu"), ("classifier_ip", "ok")]
    assert "casse" in caplog.text and "RuntimeError" in caplog.text
    assert "secret-de-test" not in caplog.text and "10.0.0.1" not in caplog.text
