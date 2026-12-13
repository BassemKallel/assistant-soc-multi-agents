# Assistant SOC multi-agents

Une application défensive qui aide un analyste SOC à comprendre un incident. L'analyste décrit les faits ou colle des journaux. Un orchestrateur choisit les agents spécialisés à solliciter, puis réunit leurs analyses dans une réponse.

Les agents **détectent, expliquent le mécanisme, citent les indicateurs et proposent des mesures de mitigation**. Leurs consignes leur interdisent de produire une attaque (payload ou exploit).

> Projet universitaire au stade de prototype. Il aide l'analyste sans le remplacer : **chaque réponse est à vérifier**. Il n'est pas prêt pour un usage en production.

## Fonctionnalités

- **Orchestration** : aucun, un ou plusieurs agents par demande (trois sont fournis), exécutés en parallèle, puis une synthèse. Une salutation, une question générale ou une demande hors sujet reçoit une réponse directe.
- **Clarification** : quand une information indispensable manque, l'agent met le traitement en pause et pose ses questions. Le traitement reprend après votre réponse, ou si vous continuez sans répondre.
- **Résultats structurés** : pour chaque agent, gravité, confiance, constats, recommandations et références MITRE ATT&CK ou CWE. L'interface isole les constats qui commencent par « Hypothèse ».
- **Vérification par le code** : l'outil `classifier_ip` indique le type des adresses IP trouvées dans le message et les réponses aux clarifications, 50 au plus (privée, publique, bouclage, plage réservée aux exemples…).
- **Interface web** : progression en direct, détail de chaque agent, historique, relance après une erreur.
- **Rapport PDF** d'une demande analysée.
- **Protection des données** : masquage **partiel** avant l'envoi au modèle (voir [Sécurité et confidentialité](#sécurité-et-confidentialité)).

## Comment ça marche

```mermaid
flowchart LR
    A[Message de l'analyste] --> R[Routeur]
    R -->|aucun agent| D[Réponse directe]
    R --> P[Agent phishing]
    R --> W[Agent web]
    R --> N[Agent réseau]
    P --> S[Synthèse]
    W --> S
    N --> S
```

Seuls les agents retenus par le routeur s'exécutent. Chaque agent est un sous-graphe LangGraph :

1. ses outils lisent le message et les réponses aux clarifications ;
2. le modèle analyse la tâche confiée par le routeur ;
3. le code valide la sortie et filtre les identifiants MITRE ATT&CK et CWE avec la liste blanche MITRE de l'agent ;
4. s'il manque une information indispensable, le graphe se met en pause pour la demander (une fois par agent et par demande, par défaut).

| Agent | Spécialité |
|---|---|
| Phishing et ingénierie sociale | E-mails suspects, liens frauduleux, usurpation, fraude au président, en-têtes SPF, DKIM et DMARC |
| Attaques web applicatives | Injection SQL, XSS, traversée de répertoires, injection de commandes, force brute sur une page de connexion web |
| Attaques réseau et accès | Force brute et password spraying (SSH, RDP), scans de ports, déni de service, mouvements latéraux |

**Technologies** : Python 3.12, LangGraph, FastAPI (réponses en flux SSE), Pydantic, SQLite, Gemini (`gemini-3.5-flash-lite`), React, TypeScript et Vite.

## Installation

### Prérequis

- [Git](https://git-scm.com/)
- [uv](https://docs.astral.sh/uv/), qui gère Python 3.12 et les dépendances du backend
- [Node.js](https://nodejs.org/) **24.15 ou plus récent** (branche 24), **22.22.2 ou plus récent** (branche 22), ou 26 et au-delà
- Une clé d'API Gemini, à créer dans [Google AI Studio](https://aistudio.google.com/apikey)

Le projet a été développé et testé sous Windows 11.

### Mise en place

```powershell
git clone -b dev https://github.com/BassemKallel/assistant-soc-multi-agents.git
cd assistant-soc-multi-agents
copy .env.example .env        # sous Linux ou macOS : cp .env.example .env
```

Ouvrez `.env` et renseignez `GEMINI_API_KEY`. Les autres lignes sont facultatives. **Ne publiez jamais ce fichier** : Git l'ignore.

```powershell
cd backend
uv sync
cd ../frontend
npm ci
```

## Lancement

Ouvrez deux terminaux à la racine du projet.

**Terminal 1, l'API :**

```powershell
cd backend
uv run python -m uvicorn app.api.main:creer --factory
```

**Terminal 2, l'interface :**

```powershell
cd frontend
npm run dev
```

Ouvrez ensuite **http://localhost:5173** (ou `http://127.0.0.1:5173`). L'API n'accepte que ces deux origines.

Une version en ligne de commande existe aussi, depuis `backend/` : `uv run python -m app.cli`.

### Avec Docker

Prérequis : Docker avec Compose, et le fichier `.env` rempli (voir [Mise en place](#mise-en-place)).

```powershell
docker compose up --build
```

L'interface est alors sur **http://localhost:5173** et l'API sur `127.0.0.1:8000`. Les deux ports ne sont publiés que sur la machine locale, car l'API n'a pas d'authentification. La clé d'API est lue dans `.env` au lancement et n'entre dans aucune image. Les conversations sont gardées dans le volume `donnees` : `docker compose down -v` les supprime.

> Construite et lancée avec Docker Desktop (Compose v5) : les deux conteneurs démarrent et l'API passe le contrôle de santé.

## Essayer

N'utilisez que des **données fictives**. Les choix et les formulations du modèle peuvent varier d'un essai à l'autre.

**Deux agents :**

```text
Hier, un employé a suivi le lien d'un faux message du service informatique et saisi son mot de passe, en pensant se connecter à https://intranet.entreprise.example/compte. Ce matin, une connexion SSH a réussi sur son compte depuis 203.0.113.99, une adresse jamais vue, après 3 échecs.
```

Les agents phishing et réseau sont attendus. Cliquez sur une carte pour voir le détail de l'agent, puis sur **Rapport PDF** sous la réponse. **Relisez la réponse avec attention** : sur ce scénario, le modèle a présenté l'intranet légitime comme le lien frauduleux.

**Clarification :**

```text
Un employé a reçu un e-mail bizarre ce matin et il pense que c'est une arnaque. Qu'en penses-tu ?
```

L'agent phishing devrait demander le contenu du message avant de conclure.

Avec une clé gratuite, une erreur de quota (429) peut apparaître : patientez, puis cliquez sur **Relancer l'analyse**.

## Rapport PDF

Sous une réponse analysée par au moins un agent, **Rapport PDF** ouvre le rapport dans un nouvel onglet. **Enregistrer en PDF** ouvre la fenêtre d'impression du navigateur : choisissez « Enregistrer au format PDF ». Le rapport est mis en forme à partir des résultats déjà produits, sans nouvel appel au modèle.

- La case **Inclure le message d'origine** est décochée par défaut. Le rapport ne reprend alors ni le message, ni les réponses aux clarifications, ni la tâche des agents, ni le titre de la conversation, et les **secrets reconnus** y sont remplacés par « [secret masqué] ». Il garde en revanche les adresses IP classées par l'outil et les informations manquantes, dont les questions restées sans réponse.
- Les adresses web (`http`, `https`, `ftp`, `ftps`, `sftp`, `www.`) et les adresses e-mail sont **désarmées** (`hxxp://site[.]example`, `nom[@]site[.]example`) pour qu'un lecteur PDF ne les rende pas cliquables. Les adresses IP restent telles quelles.
- **Relisez avant de partager.** La synthèse et les constats peuvent citer des données du message. Les adresses IP restent visibles, même internes. Un secret non reconnu, ou réécrit autrement (en majuscules par exemple), n'est pas caché. Un nom de domaine écrit seul et les autres protocoles (`file`, `smb`, `ws`…) ne sont pas désarmés.

## Configuration

| Fichier | Contenu |
|---|---|
| `.env` | La clé d'API, et au besoin des surcharges de `settings.yaml` (`__` sépare les niveaux) |
| `backend/config/settings.yaml` | Modèle, températures, délais, chemins, masquage, domaines internes, motifs de secrets, limites, origines CORS |
| `backend/config/orchestrateur.yaml` | Consignes du routeur, de la synthèse et de la réponse directe, consignes communes aux agents, messages d'erreur |
| `backend/config/agents/*.yaml` | Un fichier par agent : description, consignes, informations indispensables, listes MITRE et CWE, outils |

> **Avant tout usage avec vos propres données**, remplacez l'exemple de `domaines_internes` dans `settings.yaml` par vos domaines : seules les URL et les adresses e-mail de ces domaines sont masquées.

Le modèle par défaut ignore le réglage de température.

**Ajouter un agent** : déposez un fichier YAML dans `backend/config/agents/`, sur le modèle des trois existants, puis redémarrez l'API. Un fichier invalide ou un nom d'outil inconnu empêche le démarrage, avec un message explicite. L'interface affiche le nom technique d'un nouvel agent tant qu'aucun libellé ne lui est donné dans `frontend/src/domain/agents.ts`. La réponse directe ne cite que les trois spécialités d'origine : adaptez aussi `orchestrateur.yaml`.

## Sécurité et confidentialité

| Protection | Fonctionnement |
|---|---|
| **Masquage** | Avant chaque appel au modèle, deviennent des marqueurs : les adresses IP détectées ; les clés et jetons aux formats prévus ; les valeurs d'au moins 4 caractères écrites après `password`, `passwd`, `pwd`, `mot de passe`, `token`, `secret` ou `api_key` suivi de `=` ou `:` ; les valeurs `Authorization: Bearer` ou `Basic` ; les URL `http(s)` et les e-mails des domaines internes. Les vraies valeurs sont restaurées à l'affichage |
| **Anti-injection** | Le contenu de l'analyste est placé entre des balises, et les consignes demandent au modèle de le traiter comme une donnée. Les balises recopiées dans ce contenu sont neutralisées, ainsi que certaines variantes, **pas toutes** : l'injection de prompt n'est pas empêchée de façon garantie |
| **Sorties contrôlées** | La décision de routage et le résultat de chaque agent sont validés par Pydantic. Les techniques ATT&CK et les CWE hors de la liste blanche MITRE, écrites sous leurs formes usuelles (`T1566.002`, `CWE-89`), sont retirées des résultats des agents et de la synthèse. Ni la tâche rédigée par le routeur ni la réponse directe ne sont filtrées, pas plus que les autres identifiants (`M1032`, `TA0006`) ou d'autres écritures (`CWE: 89`) |
| **Affichage** | Dans les réponses du modèle, les liens ne sont pas cliquables, les images ne sont pas chargées et le HTML n'est pas interprété |
| **Journaux** | L'application journalise des métadonnées (agents, durées, statuts, type d'erreur), pas le contenu des messages |
| **API locale** | Écoute sur `127.0.0.1` avec la commande ci-dessus ; en-têtes `Host` et origines CORS limités |

### Ce que ces protections ne font pas

- **Le masquage n'est pas complet.** Partent en clair : les noms de machines et d'utilisateurs ; les URL et e-mails des domaines externes (ce sont les preuves à analyser) ; un domaine interne écrit sans `http://` ou en `ftp://` (ses adresses e-mail restent masquées) ; certaines écritures d'adresses IP ; les indicateurs désarmés. Le **chemin d'une requête HTTP** (après `GET`, `POST`…) part aussi tel quel, hormis des secrets reconnus, car il porte la charge à analyser.
- **Un secret peut être masqué en partie, ou pas du tout.** Par exemple, `mdp: …`, `--password …` ou `mot de passe` sans `:` ni `=` ne sont pas reconnus, pas plus qu'un mot de passe dans du JSON échappé. Sans guillemets, un secret s'arrête à la première espace ou au premier `&`.
- **`MASQUAGE_ACTIF=false` désactive tout** : les données partent en clair et le rapport ne cache aucun secret, alors que l'interface affiche toujours « IP et secrets reconnus masqués ».
- **Tout ce que le masquage ne reconnaît pas part en clair chez le fournisseur du modèle.** Consultez les conditions de Google avant d'envoyer des données réelles.
- **La base `backend/data/conversations.sqlite` contient les messages en clair**, secrets compris. Elle n'est pas chiffrée.
- **Il n'y a aucune authentification.** N'exposez pas l'API sur un réseau.
- La liste blanche MITRE vérifie qu'un identifiant est permis, **pas qu'il est pertinent**.
- Un site ouvert dans le même navigateur peut créer des conversations vides, sans pouvoir les lire ni y écrire.

## Tests

Les tests utilisent un faux modèle : aucune clé ni aucun quota ne sont nécessaires.

```powershell
cd backend
uv run python -m pytest -q # 392 tests

cd ..\frontend
npm test                  # 116 tests
npm run build             # vérification des types et construction
```

## Évaluation

20 scénarios annotés, aux données fictives : 5 par agent, 3 couvrant plusieurs spécialités et 2 qui n'appellent aucun agent ([scenarios.yaml](backend/tests/eval/scenarios.yaml)).

Mesure du 30/11/2026 avec le vrai modèle ([résumé et réponses](backend/tests/eval/resultats/resume_complet.md)) :

| Mesure | Résultat |
|---|---|
| Routage correct (liste exacte des agents) | **20 / 20** |
| Valeurs sensibles suivies envoyées en clair | **0**, sur 61 appels (hors nouvelles tentatives internes) |
| Reprises après une erreur | 0 |

**Ces chiffres ont une portée limitée.** Les scénarios sont simples et ont été rédigés par le même auteur que les consignes (un assistant IA), puis validés par l'auteur du projet avant les mesures. Entre les mesures, les consignes ont été corrigées à partir de ces mêmes scénarios. Chaque scénario n'est joué qu'une fois par mesure, et la qualité des réponses n'a été relue que par ce même assistant IA. Le compte des valeurs envoyées en clair ne porte que sur les valeurs listées pour chaque scénario, et 5 scénarios n'en listent aucune. Cette mesure n'a déclenché ni clarification ni retrait de référence : elle ne les met donc pas à l'épreuve.

**Défauts observés dans les réponses** :

- une hypothèse parfois présentée comme un fait, ou un fait donné par l'analyste présenté comme une hypothèse ;
- des agents qui sortent parfois de leur spécialité ;
- des références MITRE ou CWE parfois mal étayées ;
- des réponses qui recopient la mention « réservée aux exemples, hors des réseaux privés » produite par `classifier_ip`, ou qui nomment l'outil ;
- sur le scénario à deux agents présenté plus haut, l'intranet légitime pris pour le lien frauduleux (son adresse est masquée au modèle et le message est ambigu : c'est la cause probable).

Pour refaire une mesure (elle consomme du quota), déplacez d'abord `complet.jsonl` et `resume_complet.md` dans un sous-dossier de `tests/eval/resultats/`, sinon les scénarios déjà mesurés sont sautés. Puis, depuis `backend/` :

```powershell
uv run python -m tests.eval.evaluer complet    # ou « routage » : le routeur seul
```

## Structure du dépôt

```text
backend/
  app/
    api/        routes, flux SSE, exécution d'un traitement
    agents/     chargement et validation des agents
    graph/      graphe LangGraph : routeur, agents, synthèse, clarification
    tools/      outils exécutés avant l'analyse
    security/   masquage, anti-injection, validateur MITRE
    llm/        choix du modèle
    storage/    conversations et reprise (SQLite)
    schemas/    formats des sorties (Pydantic)
    core/       configuration et journal
    cli.py      version en ligne de commande
  config/       réglages, consignes et agents (YAML)
  tests/        tests unitaires et évaluation
frontend/
  src/
    app/        routage et disposition
    pages/      accueil, conversation, rapport
    components/ éléments de l'interface
    hooks/      état de la conversation
    api/        appels à l'API et lecture du flux
    domain/     règles d'affichage et de rédaction du rapport
```

## Limites connues

- Un seul processus serveur ; un traitement en cours ne s'annule pas, et l'interface ne se rebranche pas sur son flux (elle relit la conversation jusqu'à la réponse).
- Les conversations ne peuvent pas être supprimées.
- La taille d'un message n'est pas limitée : avec environ 2,1 Mo et 5 000 adresses IP, le masquage peut ajouter environ une minute à une demande.
- Des analyses précédentes sont renvoyées aux agents (3 au plus par agent, par défaut) sans plafond de taille.
- Deux demandes au texte identique dans une même conversation peuvent mélanger leurs analyses.
- Les agents comptent et décodent eux-mêmes ce que contiennent les journaux : vérifiez les chiffres.
- `classifier_ip` ne dit pas si une adresse est malveillante ni si une adresse privée appartient à votre organisation. Un numéro de version à quatre nombres écrit seul peut être classé comme une adresse.
- Un message écrit mais non envoyé peut être perdu en changeant de page.

## Perspectives

- Autres outils : analyse des en-têtes d'e-mail, décodage des traces encodées, comptage des échecs d'authentification.
- Services de réputation externes (AbuseIPDB, VirusTotal, NVD, WHOIS), en contrôlant les données qui sortent.
- Masquage étendu aux noms de machines et d'utilisateurs, chiffrement de la base.
- Authentification et rôles, PostgreSQL, lancement par Docker, suivi des traitements (Langfuse).
- Limite de taille des messages et des données renvoyées au modèle.

## Dépannage

| Problème | À vérifier |
|---|---|
| L'API ne démarre pas et cite `GEMINI_API_KEY` | `.env` est à la racine du projet et contient la clé |
| « L'API ne répond pas » dans l'interface | Le terminal 1 tourne et l'interface est ouverte sur `http://localhost:5173` ou `http://127.0.0.1:5173`, et pas sur une autre adresse (par exemple l'adresse IP du PC) |
| « Une stratégie de contrôle d'application a bloqué ce fichier » | Smart App Control (Windows) bloque un lanceur non signé comme `uvicorn.exe` : utilisez la forme `uv run python -m …` |
| Le port 5173 ou 8000 est déjà utilisé | Fermez l'autre serveur : l'interface exige le port 5173, et attend l'API sur le port 8000 |
| Erreur de quota ou délai dépassé | Patientez, puis cliquez sur **Relancer l'analyse** |
| Le rapport demande de redémarrer le backend | L'API en cours date d'avant la fonctionnalité : redémarrez-la dans le terminal 1 |
