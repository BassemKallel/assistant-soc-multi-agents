# Assistant SOC multi-agents

Assistant conversationnel défensif : un analyste SOC décrit un incident ou colle des traces, et des agents spécialisés par catégorie d'attaque l'aident à le comprendre et à y répondre.

## Acteurs

**Analyste** :
La personne qui utilise l'application pour examiner un incident de sécurité.
_Avoid_ : utilisateur final, client

**Orchestrateur** :
L'ensemble qui reçoit chaque message de l'analyste, choisit les agents et rédige la réponse finale.
_Avoid_ : superviseur, agent principal, manager

**Routeur** :
La partie de l'orchestrateur qui décide du type de demande et des agents à solliciter.
_Avoid_ : classifieur, dispatcher

**Agent** :
Un expert limité à une seule spécialité, qui reçoit une tâche de l'orchestrateur et rend une enveloppe.
_Avoid_ : sous-agent, worker, bot

**Spécialité** :
La catégorie d'attaque couverte par un agent : phishing et ingénierie sociale, attaques web applicatives, ou attaques réseau et accès.
_Avoid_ : domaine, compétence, type d'agent

## Échanges

**Conversation** :
Une suite de messages entre un analyste et l'orchestrateur sur un même sujet, qui garde son historique.
_Avoid_ : session, thread, chat

**Demande** :
Un message de l'analyste, avec son type : analyse, salutation, question générale ou hors-sujet.
_Avoid_ : requête, prompt, question

**Tâche** :
Ce que le routeur confie à un agent précis, formulé pour sa spécialité.
_Avoid_ : job, mission, sous-requête

**Enveloppe** :
Le résultat structuré qu'un agent rend à l'orchestrateur, identique pour toutes les spécialités.
_Avoid_ : réponse d'agent, output, rapport d'agent

**Constat** :
Une observation d'un agent sur l'incident, hypothèse explicite comprise.
_Avoid_ : finding, résultat, détection

**Synthèse** :
La réponse finale de l'orchestrateur, consolidée à partir des enveloppes.
_Avoid_ : résumé, réponse finale agrégée

**Réponse directe** :
La réponse de l'orchestrateur à une demande qui ne requiert aucun agent.
_Avoid_ : fallback, réponse par défaut

## Clarification

**Clarification** :
Une question qu'un agent pose à l'analyste parce qu'une information indispensable manque.
_Avoid_ : relance, follow-up

**Information indispensable** :
Une information sans laquelle un agent ne peut pas analyser sa tâche.
_Avoid_ : champ obligatoire, prérequis

**Hypothèse** :
Une supposition qu'un agent écrit explicitement pour combler une information utile mais non indispensable.
_Avoid_ : estimation, déduction

**Quota de clarification** :
Le nombre de clarifications qu'un agent a le droit de poser dans une demande.
_Avoid_ : limite de questions, max retries

## Confidentialité

**Masquage** :
Le remplacement des données sensibles de l'analyste par des marqueurs avant tout envoi au fournisseur LLM.
_Avoid_ : anonymisation, chiffrement

**Marqueur** :
Le substitut neutre d'une donnée masquée, comme `<IP_1>` ou `<EMAIL_1>`.
_Avoid_ : token, placeholder

**Table de correspondance** :
L'association entre chaque marqueur et sa vraie valeur, propre à une conversation.
_Avoid_ : mapping, dictionnaire

**Restauration** :
Le retour des vraies valeurs à la place des marqueurs dans la synthèse montrée à l'analyste.
_Avoid_ : démasquage, désanonymisation

**Liste blanche MITRE** :
Les techniques MITRE ATT&CK qu'un agent a le droit de citer dans ses références.
_Avoid_ : référentiel autorisé, allowlist

## Qualité

**Registre d'agents** :
L'ensemble des définitions d'agents à partir desquelles l'orchestrateur est construit au démarrage.
_Avoid_ : catalogue, plugins

**Scénario d'évaluation** :
Une demande type annotée avec les agents que le routeur doit choisir.
_Avoid_ : cas de test, exemple, benchmark
