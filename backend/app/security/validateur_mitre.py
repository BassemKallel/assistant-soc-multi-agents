"""Liste blanche MITRE : un identifiant ATT&CK ou CWE absent des listes données ne sort pas."""

import re

from app.schemas.enveloppe import Enveloppe

# Ni lettre ni chiffre autour : « APT1234 » et un horodatage ISO ne sont pas des identifiants.
# « T1110/001 » est l'écriture d'une sous-technique dans les URL ; une CWE ne s'étend pas sur 2 lignes.
# shortcut: seules ces écritures sont reconnues (ARCHITECTURE.md §7), à élargir si l'évaluation en montre d'autres.
_IDENTIFIANT = re.compile(
    r"(?<![^\W_])(?:(?P<technique>T[0-9]{4}(?:[./][0-9]{3})?)|CWE(?:[^\S\r\n]|[-\u2010-\u2015])?(?P<cwe>[0-9]+))(?![^\W_])",
    re.IGNORECASE)


def _canonique(trouve: re.Match) -> str:
    """« cwe 89 » donne « CWE-89 », « t1110/001 » donne « T1110.001 »."""
    return trouve["technique"].upper().replace("/", ".") if trouve["technique"] else f"CWE-{trouve['cwe']}"


def filtrer_texte(texte: str, autorises: frozenset[str], remplacement: str) -> str:
    """Remplace dans une phrase chaque identifiant non autorisé ; le reste est intact."""
    return _IDENTIFIANT.sub(lambda trouve: trouve[0] if _canonique(trouve) in autorises else remplacement, texte)


def filtrer_references(references: list[str], autorises: frozenset[str]) -> list[str]:
    """Les identifiants autorisés écrits dans ces références, seuls et sans doublon."""
    ecrits = (_canonique(trouve) for reference in references for trouve in _IDENTIFIANT.finditer(reference))
    return list(dict.fromkeys(identifiant for identifiant in ecrits if identifiant in autorises))


def valider_enveloppe(enveloppe: Enveloppe, autorises: frozenset[str], remplacement: str) -> Enveloppe:
    """La même enveloppe, sans aucun identifiant hors des listes de son agent."""
    textes = {champ: [filtrer_texte(texte, autorises, remplacement) for texte in getattr(enveloppe, champ)]
              for champ in ("constats", "recommandations", "infos_manquantes")}
    # Deux questions devenues identiques n'en font qu'une : sinon une réponse effacerait l'autre.
    textes["infos_manquantes"] = list(dict.fromkeys(textes["infos_manquantes"]))
    return enveloppe.model_copy(update={**textes, "references": filtrer_references(enveloppe.references, autorises)})
