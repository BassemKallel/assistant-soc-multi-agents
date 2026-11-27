import pytest

from app.cli import lire_demande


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
        ((), ""),
    ],
)
def test_une_demande_s_arrete_a_la_ligne_vide_ou_a_la_fin_de_l_entree(monkeypatch, lignes, demande):
    saisir(monkeypatch, *lignes)

    assert lire_demande() == demande
