"""Évaluation sur 20 scénarios (ARCHITECTURE.md §10), avec le même graphe que l'application.

Depuis backend/ : uv run python -m tests.eval.evaluer routage|complet|resume
« resume » réécrit les résumés à partir des lignes déjà écrites, sans aucun appel.
Aucun fichier de ce dossier ne s'appelle test_* : pytest le lancerait avec le vrai .env.
"""

import argparse
import hashlib
import json
import re
import sys
import time
from collections import Counter
from collections.abc import Callable
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Literal
from uuid import uuid4

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from pydantic import Field

from app.agents.registre import charger_registre
from app.api.erreurs import type_erreur
from app.api.flux import fin_de
from app.core.config import Config
from app.core.fichiers import ConfigInvalide, ModeleStrict, lire_yaml
from app.graph import construction
from app.graph.prompts import Prompts
from app.llm.fabrique import creer_llm

MARQUEUR = re.compile(r"<(?:IP|EMAIL|URL|SECRET)_\w*>")  # même mal formé : le modèle peut en inventer
MODES = ["routage", "complet"]
SCENARIOS = Path(__file__).parent / "scenarios.yaml"
RESULTATS = Path(__file__).parent / "resultats"


class Execution(ModeleStrict):
    pause_s: float = Field(ge=0)
    attente_apres_erreur_s: float = Field(ge=0)
    relances_max: int = Field(ge=0)


class Scenario(ModeleStrict):
    id: str
    categorie: Literal["phishing", "web", "reseau", "multi", "sans_agent"]
    message: str = Field(min_length=1)
    agents_attendus: list[str]
    precision: str | None = None  # réponse donnée si un agent pose une question
    valeurs_sensibles: list[str] = Field(default_factory=list)  # ne doivent jamais partir en clair


class Jeu(ModeleStrict):
    execution: Execution
    scenarios: list[Scenario]


class LimiteDuFournisseur(Exception):
    """La limite d'appels du fournisseur persiste : tout s'arrête, un nouveau lancement reprendra là."""


class Abandon(Exception):
    def __init__(self, genre: str, exception: str, relances: int):
        super().__init__(f"{genre} ({exception})")
        self.genre, self.relances = genre, relances


def charger(fichier: Path, registre: dict) -> Jeu:
    jeu = lire_yaml(fichier, Jeu)
    inconnus = sorted({a for s in jeu.scenarios for a in s.agents_attendus} - set(registre))
    if inconnus:
        raise ConfigInvalide(f"{fichier.name} : agents inconnus du registre : {', '.join(inconnus)}")
    return jeu


def _hacher(octets: bytes) -> str:
    return hashlib.sha256(octets).hexdigest()[:16]


def empreinte(scenario: Scenario) -> str:
    return _hacher(json.dumps(scenario.model_dump(), sort_keys=True).encode())


def lire_lignes(fichier: Path) -> list[dict]:
    return [json.loads(ligne) for ligne in fichier.read_text(encoding="utf-8").splitlines()] if fichier.exists() else []


def noter(lignes: list[dict]) -> dict:
    """Correct : exactement les agents attendus. Fonction pure, recalculable sans aucun appel."""
    categories, erreurs = {}, []
    for ligne in lignes:
        oublies = sorted(set(ligne["attendus"]) - set(ligne["obtenus"]))
        en_trop = sorted(set(ligne["obtenus"]) - set(ligne["attendus"]))
        compte = categories.setdefault(ligne["categorie"], [0, 0])
        compte[1] += 1
        if oublies or en_trop:
            erreurs.append({"id": ligne["id"], "oublies": oublies, "en_trop": en_trop})
        else:
            compte[0] += 1
    return {"corrects": len(lignes) - len(erreurs), "total": len(lignes), "categories": categories,
            "erreurs": erreurs}


def accord(premiere: list[dict], seconde: list[dict]) -> dict:
    """Entre 2 mesures : le modèle ignore la température, son routage peut varier."""
    avant = {ligne["id"]: set(ligne["obtenus"]) for ligne in premiere}
    communs = [ligne for ligne in seconde if ligne["id"] in avant]
    differents = sorted(ligne["id"] for ligne in communs if set(ligne["obtenus"]) != avant[ligne["id"]])
    return {"identiques": len(communs) - len(differents), "communs": len(communs), "differents": differents}


class _Observateur:
    """Garde ce qui part au fournisseur, hors prompt système (il vient de la config)."""

    def __init__(self, llm, envois: list[str]):
        self.llm, self.envois = llm, envois

    def invoke(self, messages):
        self.envois.append("".join(message.content for message in messages[1:]))
        return self.llm.invoke(messages)


def _construire_observe(envois: list[str], *arguments):
    """Le graphe de l'application, dont chaque envoi au LLM est aussi noté dans `envois`."""
    # shortcut: remplace la fonction le temps de construire, ne vaut que pour ce script à un seul fil ;
    # à remplacer par un paramètre de `construire_graphe` si un 2e besoin d'observer apparaît.
    reel = construction.appeler
    construction.appeler = lambda regles, llm, *reste: reel(regles, _Observateur(llm, envois), *reste)
    try:
        return construction.construire_graphe(*arguments)  # fige l'appel observé dans les nœuds
    finally:
        construction.appeler = reel


def _executer(graphe, mode: str, scenario: Scenario, execution: Execution, arrets: list[str],
              attendre: Callable) -> tuple[dict, list[dict], int]:
    """Mène un scénario à son terme ; rend l'état final, les clarifications et le nombre de reprises."""
    config = {"configurable": {"thread_id": f"eval-{scenario.id}-{uuid4()}"}}
    entree, clarifications, relances = {"messages": [HumanMessage(scenario.message)]}, [], 0
    while True:
        try:
            graphe.invoke(entree, config, interrupt_before=arrets if mode == "routage" else None)
        except Exception as erreur:
            if relances >= execution.relances_max:
                raise Abandon(type_erreur(erreur), type(erreur).__name__, relances) from erreur
            relances += 1
            attendre(execution.attente_apres_erreur_s)
            entree = None  # reprend là où l'erreur est survenue
            continue
        valeurs = graphe.get_state(config).values
        if mode == "routage":
            return valeurs, clarifications, relances
        fin = fin_de(graphe, config)
        if fin["etat"] == "terminee":
            return valeurs, clarifications, relances
        if fin["etat"] != "questions":
            raise Abandon("interne", fin["etat"], relances)
        clarifications += [{"agent": q["agent"], "questions": q["questions"]} for q in fin["questions"]]
        entree = Command(resume={q["id"]: [scenario.precision] * len(q["questions"]) if scenario.precision else []
                                 for q in fin["questions"]})


def fichier_des_abandons(fichier: Path) -> Path:
    return fichier.with_name(f"{fichier.stem}_abandons.jsonl")


def _ajouter(fichier: Path, ligne: dict) -> None:
    with fichier.open("a", encoding="utf-8") as sortie:
        sortie.write(json.dumps(ligne, ensure_ascii=False) + "\n")


def _mesures_d_envoi(envois: list[str], scenario: Scenario) -> dict:
    """Appels observés, et occurrences (valeur listée × envoi) parties en clair."""
    return {"envois": len(envois),
            "fuites": sum(valeur in envoi for envoi in envois for valeur in scenario.valeurs_sensibles)}


def _verifier(fichier: Path, scenarios: list[Scenario], contexte: str) -> dict:
    """Les lignes déjà écrites, après avoir refusé tout ce qui fausserait un total."""
    lignes = lire_lignes(fichier)
    faits = {ligne["id"]: ligne["empreinte"] for ligne in lignes}
    if len(faits) != len(lignes):
        raise ConfigInvalide(f"{fichier.name} : un scénario y est écrit 2 fois (deux lancements en même temps ?)")
    if any(ligne.get("contexte", contexte) != contexte for ligne in lignes):
        raise ConfigInvalide(f"{fichier.name} : contexte différent (modèle ou consignes changés depuis la mesure)")
    modifies = [s.id for s in scenarios if s.id in faits and faits[s.id] != empreinte(s)]
    if modifies:
        raise ConfigInvalide(f"{fichier.name} : empreinte différente pour {', '.join(modifies)}. "
                             "Les scénarios ont changé depuis la mesure.")
    return faits


def evaluer(mode: str, scenarios: list[Scenario], execution: Execution, fichier: Path, config: Config, registre: dict,
            prompts: Prompts, fabrique, checkpointer, contexte: str, attendre: Callable = time.sleep) -> None:
    """Ajoute une ligne à `fichier` par scénario terminé ; ceux qui y sont déjà ne sont pas rejoués."""
    faits = _verifier(fichier, scenarios, contexte)
    envois: list[str] = []
    graphe = _construire_observe(envois, config, registre, prompts, fabrique, checkpointer)
    arrets = [*(f"agent_{nom}" for nom in registre), "reponse_directe"]
    a_faire = [s for s in scenarios if s.id not in faits]
    for rang, scenario in enumerate(a_faire):
        if rang:
            attendre(execution.pause_s)
        envois.clear()
        debut = time.monotonic()
        try:
            valeurs, clarifications, relances = _executer(graphe, mode, scenario, execution, arrets, attendre)
        except Abandon as abandon:
            # Gardé à part : ses envois et ses fuites comptent, et une nouvelle tentative reste visible.
            _ajouter(fichier_des_abandons(fichier), {
                "id": scenario.id, "genre": abandon.genre, "relances": abandon.relances, "contexte": contexte,
                "date": datetime.now().isoformat(timespec="seconds"), **_mesures_d_envoi(envois, scenario)})
            print(f"{scenario.id} : abandonné, {abandon}", flush=True)
            if abandon.genre == "quota":
                raise LimiteDuFournisseur from abandon
            continue
        obtenus = [tache["agent"] for tache in valeurs["decision"]["taches"]]
        ligne = {"id": scenario.id, "categorie": scenario.categorie, "attendus": scenario.agents_attendus,
                 "obtenus": obtenus, "type_demande": valeurs["decision"]["type_demande"],
                 "empreinte": empreinte(scenario), "contexte": contexte,
                 "date": datetime.now().isoformat(timespec="seconds"),
                 "duree_s": round(time.monotonic() - debut, 1), "relances": relances,
                 **_mesures_d_envoi(envois, scenario)}
        if mode == "complet":
            ligne |= {"clarifications": clarifications, "enveloppes": valeurs.get("enveloppes", []),
                      "reponse": valeurs["messages"][-1].text}
        _ajouter(fichier, ligne)
        verdict = "correct" if set(obtenus) == set(scenario.agents_attendus) else "INCORRECT"
        print(f"{scenario.id} : attendus {scenario.agents_attendus} obtenus {obtenus} -> {verdict}", flush=True)


def resumer(mode: str, lignes: list[dict], attendus: list[str], retiree: str, autre: list[dict],
            abandons: list[dict]) -> str:
    """Le résumé en Markdown ; en mode complet, il donne aussi de quoi relire chaque réponse."""
    lignes = [l for l in lignes if l["id"] in attendus]
    bilan = noter(lignes)
    manquants = [i for i in attendus if i not in {l["id"] for l in lignes}]
    tous = [*lignes, *abandons]
    types = Counter(l["type_demande"] for l in lignes)
    texte = [f"# Évaluation, mode {mode}", "",
             f"- Scénarios mesurés : {len(lignes)} sur {len(attendus)}",
             f"- **Routage correct : {bilan['corrects']} / {len(attendus)}** (liste exacte des agents)"]
    if manquants:
        texte.append(f"- Non mesurés : {', '.join(manquants)}. Le score ci-dessus ne les compte pas comme corrects ;"
                     f" sur les seuls mesurés : {bilan['corrects']} / {bilan['total']}.")
    texte += [f"- Types de demande : {', '.join(f'{genre} {n}' for genre, n in sorted(types.items()))}",
              f"- Appels au fournisseur observés : {sum(l['envois'] for l in tous)} (sans les nouvelles tentatives"
              " internes), abandons compris",
              "- Occurrences (valeur × envoi) de valeurs sensibles en clair :"
              f" {sum(l['fuites'] for l in tous)}, parmi les seules valeurs listées par scénario",
              f"- Reprises après une erreur : {sum(l['relances'] for l in tous)}"]
    if abandons:
        texte.append(f"- Abandons : {', '.join(f'{a['id']} ({a['genre']})' for a in abandons)}")
    texte += ["", "| Catégorie | Corrects |", "|---|---|",
             *(f"| {categorie} | {c} / {t} |" for categorie, (c, t) in bilan["categories"].items()), ""]
    texte += [f"- {e['id']} : oubliés {e['oublies']}, en trop {e['en_trop']}" for e in bilan["erreurs"]] or [
        "Aucune erreur de routage."]
    if autre:
        comparaison = accord(autre, lignes)
        texte += ["", f"Accord avec l'autre mesure : {comparaison['identiques']} / {comparaison['communs']}"
                      f" (différents : {comparaison['differents'] or 'aucun'})"]
    if mode == "complet":
        restes = {l["id"]: n for l in lignes if (n := len(MARQUEUR.findall(l["reponse"])))}
        retraits = sum(json.dumps(l, ensure_ascii=False).count(retiree) for l in lignes)
        texte += ["", f"- Scénarios avec au moins une clarification : {sum(bool(l['clarifications']) for l in lignes)}",
                  f"- « {retiree} » : {retraits} occurrences (réponses et enveloppes réunies)",
                  f"- Marqueurs non restaurés dans les réponses : {sum(restes.values())}"
                  f" ({', '.join(restes) or 'aucun'})"]
        for l in lignes:
            texte += ["", f"## {l['id']} ({l['categorie']}) : attendus {l['attendus']}, obtenus {l['obtenus']}", ""]
            if l["clarifications"]:
                texte += [f"Clarifications : {json.dumps(l['clarifications'], ensure_ascii=False)}", ""]
            texte += ["```json", json.dumps(l["enveloppes"], ensure_ascii=False, indent=2), "```", "", l["reponse"]]
    return "\n".join(texte) + "\n"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parametres = argparse.ArgumentParser(description="Évaluation sur les scénarios")
    parametres.add_argument("mode", choices=[*MODES, "resume"])
    mode = parametres.parse_args().mode

    config = Config()
    registre = charger_registre(config.dossier_agents)
    prompts = lire_yaml(config.fichier_orchestrateur, Prompts)
    jeu = charger(SCENARIOS, registre)
    RESULTATS.mkdir(exist_ok=True)
    attendus = [s.id for s in jeu.scenarios]
    if mode == "resume":
        for mesure in MODES:
            if (RESULTATS / f"{mesure}.jsonl").exists():
                _ecrire_resume(mesure, attendus, prompts.reference_retiree)
        return
    fichier = RESULTATS / f"{mode}.jsonl"
    print(f"Empreinte de {SCENARIOS.name} : {_hacher(SCENARIOS.read_bytes())}", flush=True)
    try:
        evaluer(mode, jeu.scenarios, jeu.execution, fichier, config, registre, prompts, partial(creer_llm, config),
                InMemorySaver(), contexte=_contexte(config))
    except LimiteDuFournisseur:
        print("Limite du fournisseur : relancez la même commande plus tard, les scénarios faits seront sautés.")
    _ecrire_resume(mode, attendus, prompts.reference_retiree)


def _contexte(config: Config) -> str:
    """Ce qui, en changeant, rendrait 2 mesures incomparables : le modèle et les consignes."""
    consignes = sorted([config.fichier_orchestrateur, *config.dossier_agents.glob("*.y*ml")])
    return f"{config.llm.modeles[config.llm.fournisseur]} {_hacher(b''.join(f.read_bytes() for f in consignes))}"


def _ecrire_resume(mode: str, attendus: list[str], retiree: str) -> None:
    fichier = RESULTATS / f"{mode}.jsonl"
    lignes = lire_lignes(fichier)
    autre = lire_lignes(RESULTATS / f"{MODES[1 - MODES.index(mode)]}.jsonl")
    resume = RESULTATS / f"resume_{mode}.md"
    resume.write_text(resumer(mode, lignes, attendus, retiree, autre, lire_lignes(fichier_des_abandons(fichier))),
                      encoding="utf-8")
    print(f"{len(lignes)} / {len(attendus)} scénarios mesurés. Résumé : {resume}")


if __name__ == "__main__":
    main()
