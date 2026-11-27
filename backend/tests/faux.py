"""Faux LLM et aides communes aux tests du graphe : aucun appel réseau."""

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableLambda

from app.schemas.routage import DecisionRoutage

SALUTATION = {"type_demande": "salutation", "taches": []}
ANALYSE = {"type_demande": "analyse", "taches": [
    {"agent": "phishing", "tache": "Analyser l'e-mail"},
    {"agent": "reseau", "tache": "Analyser le log SSH"},
]}
ENVELOPPE = {"agent": "nom-invente", "statut": "termine", "gravite": "elevee", "confiance": 0.8}


def besoin(*questions):
    """Enveloppe d'un agent à qui il manque des informations."""
    return {"statut": "besoin_infos", "gravite": None, "confiance": None, "infos_manquantes": list(questions)}


class FauxLLM:
    """Rend les décisions dans l'ordre et les enveloppes prévues par agent, et note chaque appel."""

    def __init__(self, decisions, enveloppes=None, echecs_routeur=0):
        self.decisions, self.echecs_routeur, self.appels = list(decisions), echecs_routeur, []
        self.enveloppes = {nom: list(suite) for nom, suite in (enveloppes or {}).items()}
        self.registre = {}  # rempli par la fixture : sert à reconnaître l'agent appelant

    def with_structured_output(self, schema):
        def repondre(messages):
            if issubclass(schema, DecisionRoutage):
                self.appels.append(("Decision", messages))
                if self.echecs_routeur:
                    self.echecs_routeur -= 1
                    raise ValueError("sortie refusée")
                return schema.model_validate(self.decisions.pop(0))
            self.appels.append(("Enveloppe", messages))
            suite = self.enveloppes.get(self._agent(messages))
            return schema.model_validate({**ENVELOPPE, **suite.pop(0)} if suite else ENVELOPPE)

        return RunnableLambda(repondre)

    def _agent(self, messages):
        return next(nom for nom, a in self.registre.items() if messages[0].content.startswith(a.prompt))

    def invoke(self, messages):
        self.appels.append(("texte", messages))
        return AIMessage(f"réponse {len(self.appels)}")

    def appels_d_analyse(self, nom):
        """Le texte envoyé à chaque appel d'analyse de cet agent."""
        return [m[-1].content for n, m in self.appels if n == "Enveloppe" and self._agent(m) == nom]


def config_de(conversation="c1"):
    return {"configurable": {"thread_id": conversation}}


def envoyer(graphe, demande, conversation="c1"):
    return graphe.invoke({"messages": [HumanMessage(demande)]}, config_de(conversation))


def contenus(faux, nom):
    return [messages[-1].content for n, messages in faux.appels if n == nom]
