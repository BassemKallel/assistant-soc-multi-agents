"""Type de chaque adresse IP du texte : ce que le marqueur de masquage ne dit plus à l'agent."""

import re
from collections.abc import Iterator
from ipaddress import IPv4Address, IPv6Address, ip_address, ip_network

from app.core.config import ConfigOutils
from app.schemas.outil import ResultatOutil
from app.security.masquage import adresses_ip

NOM = "classifier_ip"


def _reseaux(*prefixes: str):
    return tuple(ip_network(p) for p in prefixes)


# Plages fixées par les normes : RFC 5737 et 3849, RFC 1918 et 4193, RFC 6598.
_DOCUMENTATION = _reseaux("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "2001:db8::/32")
_PRIVEES = _reseaux("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")
_PARTAGEE = _reseaux("100.64.0.0/10")
# « Chrome/120.0.0.0 » : un nom de produit à majuscule suivi de sa version, et non un chemin d'URL.
_PRODUIT_AVANT_VERSION = re.compile(r"(?<![\w/.])[A-Z][A-Za-z]*/$")
_SUITE_DE_NOMBRES = re.compile(r"\.\d")  # un identifiant à plus de 4 nombres (OID)


def _dans(adresse: IPv4Address | IPv6Address, reseaux) -> bool:
    return any(adresse in reseau for reseau in reseaux)


def _adresses(texte: str) -> Iterator[str]:
    """Les adresses du texte, sans ce qui en a seulement la forme.

    Le masquage, lui, garde tout : il préfère masquer trop. L'outil, dont le résultat fait foi, ne doit pas
    annoncer une adresse qui n'en est pas une.
    """
    # shortcut: une version à 4 nombres écrite sans nom de produit (« version 1.2.3.4 ») reste classée ; les
    # consignes demandent à l'agent d'en juger par le contexte.
    for debut, fin in sorted(adresses_ip(texte)):
        adresse = texte[debut:fin]
        if not any(c.isdigit() for c in adresse):  # « Db::add » d'une trace PHP
            continue
        if _SUITE_DE_NOMBRES.match(texte, fin) or _PRODUIT_AVANT_VERSION.search(texte[max(0, debut - 40) : debut]):
            continue
        yield adresse


def _categorie(adresse: IPv4Address | IPv6Address) -> str:
    adresse = getattr(adresse, "ipv4_mapped", None) or adresse  # « ::ffff:7f00:1 » est 127.0.0.1
    # L'ordre compte, et « is_private » ne convient pas : Python y range aussi les plages d'exemple.
    if _dans(adresse, _DOCUMENTATION):
        return "réservée aux exemples, hors des réseaux privés"
    if adresse.is_loopback:
        return "bouclage (la machine elle-même)"
    if adresse.is_link_local:
        return "lien local"
    if adresse.is_multicast:
        return "multidiffusion"
    if adresse.is_unspecified:
        return "non spécifiée"
    if _dans(adresse, _PRIVEES):
        return "privée"
    if _dans(adresse, _PARTAGEE):
        return "partagée entre abonnés d'un fournisseur (CGNAT)"
    return "publique" if adresse.is_global else "réservée"


def classifier_ip(texte: str, parametres: ConfigOutils) -> ResultatOutil:
    # Le texte exact, jamais l'adresse réécrite : le marqueur est calculé sur la chaîne.
    # shortcut: l'agent ne peut pas relier à son marqueur une IP d'un chemin HTTP, et une IP prise dans une
    # valeur masquée en entier est quand même classée (ARCHITECTURE.md §14).
    adresses = list(dict.fromkeys(_adresses(texte)))
    if not adresses:
        return ResultatOutil(outil=NOM, statut="rien_trouve")
    gardees = adresses[: parametres.entrees_max]
    return ResultatOutil(outil=NOM, statut="ok", donnees={
        "adresses": [{"adresse": a, "categorie": _categorie(ip_address(a))} for a in gardees],
        "adresses_non_listees": len(adresses) - len(gardees),
    })
