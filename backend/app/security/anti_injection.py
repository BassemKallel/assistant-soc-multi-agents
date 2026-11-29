"""Anti-injection (OWASP LLM01) : un contenu ne peut pas sortir de la zone balisée où il est placé."""

import re

# Les balises que les prompts désignent comme des données ; resultats_outils arrive avec les outils.
BALISES = ("tache", "analyses_precedentes", "demande_analyste", "precisions_analyste", "historique", "enveloppes",
           "type_demande", "resultats_outils")
# Entre le chevron et le nom : espaces, barres (dont pleine chasse) et caractères invisibles.
_INTERCALAIRES = r"[\s/\\／\u200b-\u200f\u2060\ufeff]*"
_CHEVRON_DE_BALISE = re.compile(rf"[<＜](?={_INTERCALAIRES}(?:{'|'.join(BALISES)})\b)", re.IGNORECASE)


def neutraliser(contenu: str) -> str:
    """Remplace le chevron de toute balise du prompt écrite dans un contenu ; le reste est intact."""
    return _CHEVRON_DE_BALISE.sub("‹", contenu)
