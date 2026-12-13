"""Textes envoyés au LLM : prompts de l'orchestrateur, consignes d'un agent, balises."""

from langchain_core.messages import AnyMessage, SystemMessage

from app.agents.registre import DefinitionAgent, FaiblesseCWE, TechniqueMitre
from app.core.fichiers import ModeleStrict
from app.security.anti_injection import neutraliser


class MessagesErreur(ModeleStrict):
    quota: str
    delai: str
    fournisseur: str
    interne: str


class Prompts(ModeleStrict):
    routeur: str
    consignes_agents: str
    consigne_dernier_tour: str  # ajoutée aux consignes quand l'agent ne peut plus rien demander
    synthese: str
    synthese_incomplete: str  # ajoutée à la synthèse si une analyse est incomplète
    reponse_directe: str
    information_non_fournie: str
    avertissement_incomplet: str  # champs {agent} et {infos}
    gravite_non_evaluee: str
    reference_retiree: str  # écrit à la place d'un identifiant MITRE hors liste blanche
    consigne_marqueurs: str  # ajoutée à chaque prompt système
    messages_erreur: MessagesErreur  # montrés à l'analyste par l'API, jamais envoyés au LLM


def baliser(**blocs: str) -> str:
    """Chaque bloc entre ses balises : le prompt système les désigne comme des données."""
    return "\n".join(f"<{nom}>\n{neutraliser(contenu)}\n</{nom}>" for nom, contenu in blocs.items())


def prompt_systeme(texte: str, prompts: Prompts) -> SystemMessage:
    return SystemMessage(f"{texte}\n{prompts.consigne_marqueurs}")


def lister_precisions(precisions: list[dict], non_fournie: str) -> str:
    return "\n".join(f"Question : {p['question']}\nRéponse : {p['reponse'] or non_fournie}" for p in precisions)


def presenter_analyses(analyses: list[dict], non_fournie: str) -> list[dict]:
    """Les analyses précédentes d'un agent, dans les mots où il les a connues."""
    presentees = []
    for analyse in analyses:
        precisions = lister_precisions(analyse["precisions"], non_fournie)
        presentees.append({"tache": analyse["tache"], "demande_analyste": analyse["demande"],
                           **({"precisions_analyste": precisions} if precisions else {}),
                           "enveloppe": analyse["enveloppe"]})
    return presentees


def historique(messages: list[AnyMessage], nombre: int) -> str:
    """Les `nombre` derniers messages avant la demande courante, en texte."""
    precedents = messages[:-1][-nombre:] if nombre else []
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
