"""Faux LLM et aides communes aux tests du graphe : aucun appel réseau."""

from langchain_core.exceptions import OutputParserException
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableLambda

from app.schemas.routage import DecisionRoutage

SALUTATION = {"type_demande": "salutation", "taches": []}
ANALYSE = {"type_demande": "analyse", "taches": [
    {"agent": "phishing", "tache": "Analyser l'e-mail"},
    {"agent": "reseau", "tache": "Analyser le log SSH"},
]}
INCIDENT = "Mail bizarre et connexions SSH suspectes"  # concerne les 2 agents d'ANALYSE
ENVELOPPE = {"agent": "nom-invente", "statut": "termine", "gravite": "elevee", "confiance": 0.8}


def besoin(*questions):
    """Enveloppe d'un agent à qui il manque des informations."""
    return {"statut": "besoin_infos", "gravite": None, "confiance": None, "infos_manquantes": list(questions)}


class FauxLLM:
    """Rend les décisions dans l'ordre et les enveloppes prévues par agent, et note chaque appel.

    Une enveloppe prévue peut être une fonction du message reçu ; `echo` fait répéter ce message en texte.
    """

    def __init__(self, decisions, enveloppes=None, echecs_routeur=0, echo=False, pannes_texte=()):
        self.echo, self.pannes_texte = echo, list(pannes_texte)
        self.decisions, self.echecs_routeur, self.appels = list(decisions), echecs_routeur, []
        self.enveloppes = {nom: list(suite) for nom, suite in (enveloppes or {}).items()}
        self.registre = {}  # rempli par la fixture : sert à reconnaître l'agent appelant
        self.analyses = []  # (agent, messages, statuts proposés au LLM) par appel d'analyse

    def with_structured_output(self, schema):
        def repondre(messages):
            if issubclass(schema, DecisionRoutage):
                self.appels.append(("Decision", messages))
                if self.echecs_routeur:
                    self.echecs_routeur -= 1
                    raise OutputParserException("sortie refusée")
                decision = self.decisions.pop(0)
                if callable(decision):
                    decision = decision(messages[-1].content)
                return schema.model_validate(decision)
            self.appels.append(("Enveloppe", messages))
            agent = self._agent(messages)
            self.analyses.append((agent, messages, schema.model_json_schema()["properties"]["statut"]["enum"]))
            suite = self.enveloppes.get(agent)
            prevue = suite.pop(0) if suite else {}
            if callable(prevue):
                prevue = prevue(messages[-1].content)
            return schema.model_validate({**ENVELOPPE, **prevue})

        return RunnableLambda(repondre)

    def _agent(self, messages):
        return next(nom for nom, a in self.registre.items() if messages[0].content.startswith(a.prompt))

    def invoke(self, messages):
        self.appels.append(("texte", messages))
        if self.pannes_texte:
            self.pannes_texte.pop(0)(messages[-1].content)
        return AIMessage(messages[-1].content if self.echo else f"réponse {len(self.appels)}")

    def messages_d_analyse(self, nom):
        return [messages for agent, messages, _ in self.analyses if agent == nom]

    def consignes_d_analyse(self, nom):
        """Le prompt système de chaque appel d'analyse de cet agent."""
        return [messages[0].content for messages in self.messages_d_analyse(nom)]

    def appels_d_analyse(self, nom):
        """Le texte envoyé à chaque appel d'analyse de cet agent."""
        return [messages[-1].content for messages in self.messages_d_analyse(nom)]

    def statuts_proposes(self, nom):
        return [statuts for agent, _, statuts in self.analyses if agent == nom]


ADRESSE_D_EXEMPLE = "réservée aux exemples, hors des réseaux privés"  # catégorie rendue par classifier_ip


def outil_qui_plante(texte, parametres):
    """Un outil en panne dont l'erreur cite le texte reçu, comme une vraie exception pourrait le faire."""
    raise RuntimeError(f"texte reçu : {texte}")


def config_de(conversation="c1"):
    return {"configurable": {"thread_id": conversation}}


def envoyer(graphe, demande, conversation="c1"):
    return graphe.invoke({"messages": [HumanMessage(demande)]}, config_de(conversation))


def contenus(faux, nom):
    return [messages[-1].content for n, messages in faux.appels if n == nom]


def enveloppe_de(etat, agent):
    return next(e for e in etat["enveloppes"] if e["agent"] == agent)
