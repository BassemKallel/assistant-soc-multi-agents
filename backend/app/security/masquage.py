"""Masquage des données sensibles de l'analyste, et restauration.

Un marqueur est calculé à partir de la valeur et de la clé de masquage de la conversation : la même
valeur donne le même marqueur partout, et les tables d'agents parallèles se réunissent sans conflit.
Les valeurs déjà masquées restent masquées même quand leur contexte (« password= ») a disparu (ADR 0005).

La détection n'est pas exhaustive. En cas de doute, ces règles préfèrent masquer trop.
"""

import hashlib
import hmac
import ipaddress
import re
from bisect import bisect_left, insort
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass

_DEBUT_URL = re.compile(r"https?://", re.IGNORECASE)
# Le corps d'une URL va jusqu'à un espace, un guillemet, un chevron ou la jointure d'un lien Markdown.
_CORPS_URL = re.compile(r"(?:(?!\]\()[^\s\"'<>])*")
# Identifiants bornés : sans borne, le temps croîtrait avec le carré de la longueur.
_HOTE = re.compile(r"https?://(?:[^/?#\s\"'<>]{0,256}@)?([\w.-]+)", re.IGNORECASE)
# Le regard en arrière ne fait partir la recherche qu'en début de mot : temps proportionnel à la taille.
_EMAIL = re.compile(r"(?<![\w.%+-])[\w.%+-]+@([\w-]+(?:\.[\w-]+)+)")
# Cible d'une requête HTTP, arrêtée au premier espace ou guillemet : la suite de la ligne reste masquée.
_CHEMIN_HTTP = re.compile(r'\b(?:GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+(/[^\s"]*)')
_IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?!\d)")  # un port collé (tcpdump) ne la cache pas
# Candidats IPv6 : les mots entiers à au moins deux « : », qu'ipaddress tranche.
_JETON = re.compile(r"[0-9A-Za-z:]+")
_PREMIER_SEGMENT = re.compile(r"[0-9A-Za-z]+:(?!:)")
_HORS_HEXADECIMAL = re.compile(r"[G-Zg-z]")  # un tel segment est un libellé (« IP: »), pas une adresse
_SUITE_IPV4 = re.compile(r"\.\d")
# Tolère les chevrons perdus ou échappés par le modèle.
_MARQUEUR = re.compile(r"(?:\\?<)?\b((?:IP|EMAIL|URL|SECRET)_[0-9a-f]{6})\b(?:\\?>)?")


@dataclass(frozen=True)
class Regles:
    domaines_internes: tuple[str, ...]
    motifs_secrets: tuple[re.Pattern[str], ...]
    actif: bool = True

    def est_interne(self, hote: str) -> bool:
        """Le domaine lui-même ou un sous-domaine, jamais un nom qui lui ressemble."""
        hote = hote.lower().rstrip(".")
        return any(hote == d or hote.endswith(f".{d}") for d in (d.lower() for d in self.domaines_internes))


def _urls_internes(texte: str, regles: Regles) -> Iterator[tuple[int, int]]:
    # Chaque « http » est examiné : une URL interne peut être imbriquée dans une URL externe.
    deja_couvert = 0
    for debut in _DEBUT_URL.finditer(texte):
        if debut.start() < deja_couvert:
            continue
        hote = _HOTE.match(texte, debut.start())
        if hote and regles.est_interne(hote.group(1)):
            url = _CORPS_URL.match(texte, debut.start()).group().rstrip(".,;:!?)}]")
            deja_couvert = debut.start() + len(url)
            yield debut.start(), deja_couvert


def _emails_internes(texte: str, regles: Regles) -> Iterator[tuple[int, int]]:
    return (m.span() for m in _EMAIL.finditer(texte) if regles.est_interne(m.group(1)))


def _a_un_separateur(valeur: str) -> bool:
    return "," in valeur or ";" in valeur


def _secrets(texte: str, regles: Regles, chemins: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Chaque correspondance d'un motif : son groupe « secret » s'il en a un (le libellé reste visible).

    Dans un chemin HTTP, un secret s'arrête à « , » ou « ; » : ce qui suit peut être la charge d'une attaque.
    S'il n'y a aucun début exploitable avant ce séparateur, la chaîne entière reste masquée.
    """
    zones = [t.span("secret" if "secret" in motif.groupindex else 0)
             for motif in regles.motifs_secrets for t in motif.finditer(texte)]
    # Les positions où un motif s'arrête de lui-même avant tout séparateur.
    debuts_arretes = {d for d, f in zones if not _a_un_separateur(texte[d:f])}
    return sorted((d, f) for d, f in zones
                  if _libre(chemins, d, d + 1) or d not in debuts_arretes or not _a_un_separateur(texte[d:f]))


def _reunir_les_chevauchements(zones: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Aucun motif ne doit laisser dépasser le reste d'un autre. `zones` est triée."""
    reunies: list[tuple[int, int]] = []
    for debut, fin in zones:
        if reunies and debut < reunies[-1][1]:
            reunies[-1] = (reunies[-1][0], max(reunies[-1][1], fin))
        else:
            reunies.append((debut, fin))
    return reunies


def _candidats_ip(texte: str) -> Iterator[tuple[int, int]]:
    for jeton in _JETON.finditer(texte):
        # « ::ffff:10.0.0.5 » : la règle IPv4 s'en charge.
        if jeton.group().count(":") < 2 or _SUITE_IPV4.match(texte, jeton.end()):
            continue
        debut, fin = jeton.span()
        # « \\n2001:… » écrit en toutes lettres : la lettre de l'échappement n'est pas dans l'adresse.
        if texte[debut] in "ntr" and texte[debut - 1 : debut] == "\\":
            debut += 1
        segment = _PREMIER_SEGMENT.match(texte, debut, fin)
        if segment and _HORS_HEXADECIMAL.search(segment.group()):
            debut = segment.end()
        if texte[debut:fin].endswith(":") and not texte[debut:fin].endswith("::"):
            fin -= 1
        yield debut, fin
    yield from (t.span() for t in _IPV4.finditer(texte))


def adresses_ip(texte: str) -> Iterator[tuple[int, int]]:
    """Les positions des adresses IP du texte : la même détection pour le masquage et pour les outils."""
    for debut, fin in _candidats_ip(texte):
        valeur = texte[debut:fin]
        if not any(c.isalnum() for c in valeur):  # « :: » seul
            continue
        try:
            ipaddress.ip_address(valeur)
        except ValueError:
            continue
        yield debut, fin


def _est_secret(marqueur: str) -> bool:
    return marqueur.startswith("<SECRET_")


def _marqueur(type_: str, valeur: str, cle: str) -> str:
    # shortcut: 24 bits, collision négligeable à l'échelle d'une conversation ; à allonger au-delà
    empreinte = hmac.new(cle.encode(), valeur.encode(), hashlib.sha256).hexdigest()[:6]
    return f"<{type_}_{empreinte}>"


def _occurrences(valeur: str, texte: str) -> Iterator[tuple[int, int]]:
    """Les endroits où une valeur connue apparaît entière, jamais au milieu d'un mot."""
    avant = r"(?<!\w)" if valeur[:1].isalnum() else ""
    apres = r"(?!\w)" if valeur[-1:].isalnum() else ""
    return (t.span() for t in re.finditer(avant + re.escape(valeur) + apres, texte))


def _libre(zones: list[tuple], debut: int, fin: int) -> bool:
    """`zones` : triées et sans chevauchement. Seule la dernière commencée avant `fin` peut gêner."""
    rang = bisect_left(zones, (fin,))
    return rang == 0 or zones[rang - 1][1] <= debut


def masquer(texte: str, cle: str, regles: Regles, connues: dict[str, str] | None = None) -> tuple[str, dict[str, str]]:
    """Le texte masqué, et la table de correspondance de cet appel (marqueur → vraie valeur).

    `connues` est la table de la conversation : ses valeurs sont masquées où qu'elles réapparaissent.
    """
    if not regles.actif:
        return texte, {}
    chemins = [m.span(1) for m in _CHEMIN_HTTP.finditer(texte)]  # jamais masqués : ils portent l'attaque
    pris: list[tuple[int, int, str]] = []  # (début, fin, marqueur), triés

    def prendre(zones, protegees, marqueur_de):
        for debut, fin in zones:
            if _libre(protegees, debut, fin) and _libre(pris, debut, fin):
                insort(pris, (debut, fin, marqueur_de(debut, fin)))

    secrets = _secrets(texte, regles, chemins)
    # Par priorité décroissante : une zone déjà prise n'est plus examinée.
    for type_, zones, protegees in (
        ("URL", _urls_internes(texte, regles), chemins),
        ("SECRET", _reunir_les_chevauchements(secrets), []),  # masqués partout, chemins compris
        ("EMAIL", _emails_internes(texte, regles), chemins),
        ("IP", adresses_ip(texte), chemins),
    ):
        prendre(zones, protegees, lambda d, f: _marqueur(type_, texte[d:f], cle))
    deja_prises = Counter(texte[d:f] for d, f, _ in pris)
    # Les plus longues d'abord, pour ne pas découper une valeur qui en contient une autre.
    for marqueur, valeur in sorted((connues or {}).items(), key=lambda paire: -len(paire[1])):
        # Raccourci de vitesse : rien à chercher si chaque apparition est déjà masquée par une règle.
        if valeur in texte and texte.count(valeur) > deja_prises[valeur]:
            protegees = [] if _est_secret(marqueur) else chemins
            prendre(_occurrences(valeur, texte), protegees, lambda d, f: marqueur)
    morceaux, table, position = [], {}, 0
    for debut, fin, marqueur in pris:
        table[marqueur] = texte[debut:fin]
        morceaux += [texte[position:debut], marqueur]
        position = fin
    # Chaque secret reconnu est mémorisé, même réuni à un autre : « password=X,user=bob » masque la
    # chaîne entière et retient aussi « X », qui peut réapparaître seul.
    memorises = {_marqueur("SECRET", texte[d:f], cle): texte[d:f] for d, f in secrets}
    return "".join(morceaux) + texte[position:], {**memorises, **table}


def parcourir(valeur, transformer: Callable[[str], str], intacts: frozenset[str] = frozenset()):
    """Applique `transformer` à chaque texte d'une structure de listes et de dictionnaires.

    Ce qui est rangé sous une clé de `intacts` reste tel quel.
    """
    if isinstance(valeur, str):
        return transformer(valeur)
    if isinstance(valeur, list):
        return [parcourir(v, transformer, intacts) for v in valeur]
    if isinstance(valeur, dict):
        return {nom: v if nom in intacts else parcourir(v, transformer, intacts) for nom, v in valeur.items()}
    return valeur


def masquer_structure(valeur, cle: str, regles: Regles, connues: dict[str, str] | None = None,
                      intacts: frozenset[str] = frozenset()):
    """Masque chaque texte AVANT toute sérialisation : en JSON, un saut de ligne cacherait une valeur.

    Un premier passage apprend les valeurs : une valeur apprise loin dans la structure est aussi
    masquée là où elle apparaît plus tôt sans son contexte. `intacts` : les clés dont la valeur est
    écrite par le code, jamais par l'analyste.
    """
    apprises: dict[str, str] = {}

    def apprendre(texte: str) -> str:
        apprises.update(masquer(texte, cle, regles, connues)[1])
        return texte

    parcourir(valeur, apprendre, intacts)
    toutes = {**(connues or {}), **apprises}
    table: dict[str, str] = {}

    def remplacer(texte: str) -> str:
        masque, utilisee = masquer(texte, cle, regles, toutes)
        table.update(utilisee)
        return masque

    return parcourir(valeur, remplacer, intacts), table


def secrets_reconnus(table: dict[str, str]) -> list[str]:
    """Les valeurs que le masquage a reconnues comme des secrets dans une table de correspondance."""
    return sorted({valeur for marqueur, valeur in table.items() if _est_secret(marqueur)})


def restaurer(valeur, table: dict[str, str]):
    """Remet les vraies valeurs dans un texte, une liste ou un dictionnaire."""
    return parcourir(valeur, lambda texte: _MARQUEUR.sub(lambda t: table.get(f"<{t.group(1)}>", t.group()), texte))
