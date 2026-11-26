# Architecture : Assistant SOC multi-agents

Référence de toutes les décisions validées avec l'utilisateur le 26 novembre 2026. Une décision absente de ce fichier n'est pas prise : elle se propose à l'utilisateur avant d'être codée. Le vocabulaire est défini dans `CONTEXT.md`.

## 1. Décisions validées

| Domaine | Décision |
|---|---|
| Utilisateurs | Analystes SOC / blue team |
| Posture | Défensive uniquement : détection, explication, indicateurs, mitigation |
| Contexte | Projet universitaire. Livrables : rapport, démo, code sur GitHub. Rendu le lundi 30/11/2026 |
| Langue | Français partout, prompts internes compris |
| Stack | Python, LangGraph, FastAPI, React (Vite), `docker-compose` |
| Fournisseur LLM | Groq (modèle open source de catégorie 70B) par défaut, Gemini en repli. Bascule par `.env` |
| Orchestration | Routeur à sortie structurée, puis exécution parallèle des agents choisis (`Send`), puis synthèse |
| Clarification | Chaque agent interrompt le graphe lui-même (`interrupt()`), une fois au plus. Les questions simultanées s'affichent groupées |
| Registre | 100 % YAML. Un nouvel agent est pris en compte au redémarrage |
| Persistance | SQLite (`SqliteSaver`) |
| Authentification | Aucune (démo locale) |
| Sécurité | Masquage neutre avec restauration, garde-fou anti-injection, logs de métadonnées, liste blanche MITRE |
| Contexte conversationnel | Le routeur reçoit les 6 derniers échanges |
| Hors spécialité | Réponse directe de l'orchestrateur. Le hors-sujet reçoit un refus poli |
| Observabilité | Logs structurés en local |
| Outils d'agents | Aucun pour le MVP. Champ `tools: []` présent dans chaque YAML |
| Qualité | Tests unitaires et 20 scénarios d'évaluation, exécutés sur Groq et Gemini |
| Températures | Routeur 0. Agents et synthèse 0,2. Même modèle partout, surchargeable par agent |

ADR : `docs/adr/0001-langgraph-plutot-que-google-adk.md`, `docs/adr/0002-clarification-portee-par-chaque-agent.md`.

## 2. Flux du graphe

```
START
  → masquage          remplace IP, e-mails, tokens et clés, URL par des marqueurs
  → routeur           produit la décision de routage (historique : 6 échanges)
  ├─ aucun agent ─→ reponse_directe ───────────────────────────────┐
  └─ Send ×N, en parallèle                                          │
       → analyse_<agent>        nœud générique instancié depuis le YAML
       → precisions_<agent>     interrupt() si besoin_infos et quota restant,
                                puis retour à analyse_<agent> avec la réponse
       → validation             Pydantic + liste blanche MITRE
  → synthese          consolide les enveloppes en réponse finale
  → restauration      remet les vraies valeurs à la place des marqueurs ←┘
END
```

L'analyse et la demande de précisions sont deux nœuds séparés : à la reprise, LangGraph ré-exécute le nœud qui contient `interrupt()` depuis son début. Isoler l'interruption évite de refaire l'appel LLM d'analyse. À confirmer au jalon J2.

## 3. Contrats de données

### Décision de routage (sortie du routeur)

| Champ | Contenu |
|---|---|
| `type_demande` | `analyse`, `salutation`, `question_generale`, `hors_sujet` |
| `agents` | Liste des noms d'agents retenus, vide si réponse directe |
| `taches` | Pour chaque agent retenu, la tâche formulée par le routeur |

### Enveloppe (sortie de chaque agent)

| Champ | Contenu |
|---|---|
| `agent` | Nom de l'agent |
| `statut` | `termine`, `besoin_infos`, `hors_perimetre` |
| `constats` | Observations, hypothèses explicites comprises |
| `gravite` | `faible`, `moyenne`, `elevee`, `critique` |
| `confiance` | De 0 à 1 |
| `recommandations` | Mesures de mitigation |
| `references` | Identifiants MITRE ATT&CK et CWE, filtrés par la liste blanche |
| `infos_manquantes` | Questions pour l'analyste quand le statut est `besoin_infos` |

Aucun champ propre à une spécialité dans le MVP.

## 4. Les trois agents

| | Phishing et ingénierie sociale | Attaques web applicatives | Attaques réseau et accès |
|---|---|---|---|
| **Couvre** | E-mails suspects, liens frauduleux, usurpation, fraude au président, en-têtes SPF/DKIM/DMARC | SQLi, XSS, traversée de répertoires, injection de commandes (OWASP Top 10) dans les logs HTTP ou les requêtes | Brute force et password spraying (SSH, RDP), scans de ports, DoS/DDoS, mouvements latéraux |
| **Ne couvre pas** | Ce qui se passe sur la machine après le clic | L'infrastructure réseau, le serveur lui-même | Les attaques sur une application web précise |
| **Indispensable** | Le contenu du message suspect (corps, expéditeur ou lien) | Au moins une requête ou une ligne de log HTTP suspecte | Un extrait de log ou une description chiffrée (volume, période, service visé) |
| **Utile, non bloquant** | En-têtes complets, action de l'utilisateur (clic, identifiants saisis) | Serveur, technologie de l'application, code de réponse HTTP | Service exposé ou interne, échecs seuls ou réussite finale |

Règle de limite : un brute force contre la page de connexion d'une application web va à l'agent web. Un brute force contre un service réseau (SSH, RDP) va à l'agent réseau. Cette règle figure dans la description YAML des deux agents.

## 5. Registre d'agents (un YAML par agent)

| Champ | Rôle |
|---|---|
| `nom`, `description` | La description est ce que lit le routeur pour choisir |
| `limites` | Règles de partage avec les agents voisins |
| `prompt` | Instructions de l'agent |
| `infos_indispensables` | Ce qui déclenche `besoin_infos` |
| `max_clarifications` | 1 par défaut |
| `mitre_autorises` | 10 à 15 techniques (identifiant + nom), tirées de attack.mitre.org |
| `modele`, `temperature` | Facultatifs, surchargent les valeurs globales |
| `tools` | `[]` dans le MVP |

Le graphe se construit au démarrage à partir du dossier `config/agents/`. Ajouter un agent, c'est déposer un YAML et redémarrer.

## 6. Clarification

- Un agent bloque uniquement sur ses informations indispensables. Pour le reste, il écrit des hypothèses explicites dans `constats`.
- Une clarification par agent au plus. Après la réponse, l'agent conclut même avec des informations incomplètes : `confiance` basse, hypothèses listées.
- Les interruptions d'une même étape remontent ensemble. L'interface les affiche dans un seul bloc, une question par agent. La reprise envoie une réponse par identifiant d'interruption.

## 7. Sécurité

- **Masquage** : IP, e-mails, tokens et clés API, URL sont remplacés par des marqueurs neutres (`<IP_1>`, `<EMAIL_1>`…). La table de correspondance vit dans l'état de la conversation et n'est jamais envoyée au LLM. La restauration a lieu sur la réponse finale. Activable par config. Le marqueur neutre efface la distinction IP interne/externe : l'analyste la précise, ou l'agent la demande.
- **Anti-injection** (OWASP LLM01) : le contenu de l'analyste est délimité par des balises et le prompt système impose de le traiter comme donnée. Les sorties sont validées par Pydantic, avec une relance en cas d'échec.
- **Logs** : métadonnées seulement (conversation, agents, durées, statuts).
- **Liste blanche MITRE** : un identifiant absent de la liste de l'agent est retiré de l'enveloppe.
- **Fournisseur** : la politique de rétention des données de Groq et Gemini est documentée dans le rapport.

## 8. Configuration

- `.env` (secrets) : clés API Groq et Gemini.
- `config/settings.yaml` (surchargeable par `.env`) : fournisseur et modèle, températures, chemin du fichier SQLite, activation du masquage, taille de l'historique du routeur, origines CORS, niveau de logs.
- `config/agents/*.yaml` : un fichier par agent (section 5).

Les noms exacts des variables se fixent au jalon J1 et se lisent ensuite dans `.env.example`.

## 9. API et interface

| Route | Rôle |
|---|---|
| `POST /conversations` | Crée une conversation |
| `POST /conversations/{id}/messages` | Envoie un message, réponse en flux SSE |
| `POST /conversations/{id}/resume` | Répond aux clarifications (une réponse par identifiant), réponse en flux SSE |
| `GET /conversations` | Liste l'historique |
| `GET /conversations/{id}` | Détail d'une conversation |

Le format des événements SSE se fixe au jalon J2, avant le travail sur le front.

Interface React : fil de discussion, progression en direct (routage, agents en cours, synthèse), formulaire de clarification groupé, historique des conversations.

## 10. Évaluation

20 scénarios annotés (message → agents attendus) :
- 15 scénarios mono-agent, 5 par agent ;
- 3 scénarios multi-agents ;
- 2 scénarios de salutation ou hors-sujet.

Un script calcule le taux de routage correct sur Groq puis sur Gemini. Le résultat alimente le chapitre « Résultats » du rapport.

## 11. Structure du dépôt

```
backend/
  app/
    api/         routes, SSE
    core/        config, logging
    llm/         fabrique de modèles
    graph/       état, construction, nœuds
    agents/      chargement et validation du registre
    security/    masquage, anti-injection, validateur MITRE
    schemas/     décision de routage, enveloppe
  config/        settings.yaml, agents/*.yaml
  tests/         unit/, eval/
frontend/
docs/adr/
AGENTS.md  CLAUDE.md  ARCHITECTURE.md  CONTEXT.md  PROGRESS.md
.env.example  .gitignore  docker-compose.yml  README.md
```

## 12. Risques

| Risque | Mitigation |
|---|---|
| Limites de débit du niveau gratuit de Groq (≈ 5 appels par message, 40 exécutions d'évaluation) | Relances avec temporisation, appels simultanés limités, évaluation lancée tôt le dimanche |
| Ré-exécution du nœud à la reprise après `interrupt()` | Nœuds analyse et précisions séparés (section 2) |
| Reprise de plusieurs interruptions parallèles : dépend de la version de LangGraph | Version fixée au J1, cas testé en premier au J2 |
| Sorties structurées moins fiables sur les modèles open source | Modèle 70B, validation avec relance, bascule vers Gemini |
| SSE combiné aux interruptions côté React | Format des événements fixé au J2 |
| Docker consommateur de temps | Limité à 2 h. Lancement manuel documenté dans le README en repli |
| Planning serré (≈ 30 h seul, rapport compris) | Arbitrage à chaque jalon : si l'API n'est pas complète samedi soir, l'interface se simplifie |

## 13. Perspectives (hors MVP)

- Fusion des questions de clarification en doublon par l'orchestrateur
- Masquage des noms de machines et d'utilisateurs, marqueurs porteurs de sens (`<IP_PRIVEE_1>`)
- Outils externes : AbuseIPDB, VirusTotal, base de CVE
- Langfuse auto-hébergé
- Authentification JWT et rôles
- PostgreSQL
- Rechargement à chaud des agents
- Champs propres à chaque spécialité dans l'enveloppe
