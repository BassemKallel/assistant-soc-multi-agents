"""Textes envoyés au LLM : prompts de l'orchestrateur, consignes d'un agent, balises."""

from langchain_core.messages import AnyMessage, SystemMessage

from app.agents.registre import DefinitionAgent, FaiblesseCWE, TechniqueMitre
from app.core.fichiers import ModeleStrict
from app.security.anti_injection import neutraliser


class Prompts(ModeleStrict):
    routeur: str
    consignes_agents: str
    consigne_dernier_tour: str  # ajoutée aux consignes quand l'agent ne peut plus rien demander
    synthese: str
    reponse_directe: str
    information_non_fournie: str
    avertissement_incomplet: str  # champs {agent} et {infos}
    gravite_non_evaluee: str
    reference_retiree: str  # écrit à la place d'un identifiant MITRE hors liste blanche
    consigne_marqueurs: str  # ajoutée à chaque prompt système


def baliser(**blocs: str) -> str:
    """Chaque bloc entre ses balises : le prompt système les désigne comme des données."""
    return "\n".join(f"<{nom}>\n{neutraliser(contenu)}\n</{nom}>" for nom, contenu in blocs.items())


def prompt_systeme(texte: str, prompts: Prompts) -> SystemMessage:
    return SystemMessage(f"{texte}\n{prompts.consigne_marqueurs}")


def lister_precisions(precisions: list[dict], non_fournie: str) -> str:
    return "\n".join(f"Question : {p['question']}\nRéponse : {p['reponse'] or non_fournie}" for p in precisions)


def historique(messages: list[AnyMessage], echanges: int) -> str:
    """Les `echanges` derniers échanges avant la demande courante, en texte."""
    precedents = messages[:-1][-2 * echanges :] if echanges else []
    roles = {"human": "Analyste", "ai": "Assistant"}
    return "\n".join(f"{roles[m.type]} : {m.text}" for m in precedents)


def presenter_agents(registre: dict[str, DefinitionAgent]) -> str:
    """Ce que lit le routeur pour choisir : description et limites de chaque agent."""
    return "\n".join(f"- {a.nom} : {a.description} {' '.join(a.limites)}" for a in registre.values())


def _lister(references: list[TechniqueMitre] | list[FaiblesseCWE]) -> str:
    return "\n".join(f"- {r.id} : {r.nom}" for r in references) or "(aucune)"


def consignes(agent: DefinitionAgent, prompts: Prompts) -> str:
    return agent.prompt + "\n" + prompts.consignes_agents.format(
        infos_indispensables="\n".join(f"- {i}" for i in agent.infos_indispensables),
        non_fournie=prompts.information_non_fournie,
        mitre=_lister(agent.mitre_autorises),
        cwe=_lister(agent.cwe_autorises),
    )
