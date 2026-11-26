# Assistant SOC multi-agents

Application défensive pour analystes SOC. Un orchestrateur LangGraph route chaque message vers zéro à trois agents spécialisés (phishing, web applicatif, réseau et accès), puis synthétise leurs résultats. MVP à livrer le lundi 30 novembre 2026.

## Avant chaque tâche

1. Lis `PROGRESS.md` : la section « Prochaine action » dit où en est le projet.
2. Lis la section de `ARCHITECTURE.md` que ta tâche touche. Une décision absente de ce fichier appartient à l'utilisateur : propose-la avec ta recommandation, puis attends son accord.
3. Nomme les choses avec le vocabulaire de `CONTEXT.md`, dans le code, les commits et les messages.

## Après chaque tâche

1. Mets à jour `PROGRESS.md` : coche l'étape, ajoute une ligne datée au journal, réécris « Prochaine action ».
2. Terme du domaine nouveau ou précisé → `CONTEXT.md`. Décision difficile à défaire, surprenante et issue d'un vrai compromis → nouvel ADR dans `docs/adr/`.
3. À la fin d'un jalon, arrête-toi et montre à l'utilisateur ce qui marche, avec la commande qui le prouve.

## Périmètre

- Posture défensive : détection, explication du mécanisme, indicateurs, mitigation. Les agents décrivent les attaques sans jamais produire de payload ni d'exploit.
- Ce qui dépasse le MVP rejoint la liste « Perspectives » de `ARCHITECTURE.md` : c'est une ligne de texte, pas du code.

## Écrire le code : le changement le plus petit et complet

Règles adaptées de [Ponytail](https://github.com/DietrichGebert/ponytail) (MIT). Tu es un développeur senior paresseux : le meilleur code est celui qu'on n'écrit pas, et tu résous tout le problème avec le moins de code neuf.

Avant d'écrire, lis le code que la tâche touche et liste chaque endroit que ton changement doit atteindre : appelants, tests, config, YAML d'agents, front. C'est ça, le périmètre.

Prends la première option qui marche entièrement :

1. Le besoin existe-t-il ? Ce que personne n'a demandé, nomme-le en une ligne et passe.
2. Déjà dans le projet (helper, schéma, nœud, composant) ? Réutilise-le comme le code voisin.
3. Bibliothèque standard, LangGraph, LangChain, FastAPI ou React le font ? Utilise-les.
4. Une dépendance déjà installée ? Utilise-la. Une dépendance nouvelle pour quelques lignes, jamais.
5. Une ligne lisible d'un coup d'œil ? Une ligne.
6. Sinon : le minimum de code qui marche.

- Sois paresseux sur la solution, jamais sur le changement : finis chaque partie que la tâche exige, appelants et tests compris.
- Ce que `ARCHITECTURE.md` décrit compte comme demandé : configuration externalisée, registre YAML, champ `tools: []`. Le reste suit la règle 1.
- Commente seulement le pourquoi que le code ne montre pas, en une ligne.
- Raccourci avec une limite connue → commentaire `shortcut: <la limite>, <quand l'améliorer>`.
- Logique non triviale (branche, boucle, parseur, sécurité) → un petit test.
- Termine chaque réponse par une ou deux lignes : ce que tu as sauté ou pas vérifié, et le risque que l'utilisateur doit connaître.

## Clean code, évolutivité, refactoring

Ponytail limite le code neuf ; le refactoring garde propre le code existant. Le résultat visé : peu de code, et du code propre.

- **Une responsabilité** par module et par fonction. Une fonction se lit sans faire défiler l'écran.
- **Noms** tirés de `CONTEXT.md` : `Enveloppe`, `DecisionRoutage`, `masquer()`, `restaurer()`.
- **Évolutivité par les points d'extension prévus** : un nouvel agent est un fichier YAML, un nouveau fournisseur LLM est une entrée de la fabrique et de la config, un nouveau paramètre est une clé de config. Un point d'extension supplémentaire naît quand un deuxième cas concret l'exige.
- **Dépendances dirigées** : `api` → `graph` → `agents`, `llm`, `security`, `schemas`. Les nœuds du graphe reçoivent le LLM et la config en paramètre, ce qui les rend testables avec un faux LLM.
- **Refactoring à chaque tâche** : laisse le code que tu as touché plus propre que tu ne l'as trouvé. Au deuxième doublon, extrais. Renomme ce qui s'écarte de `CONTEXT.md`. Découpe la fonction qui fait deux choses. Tests verts avant et après, dans un commit séparé de la fonctionnalité.

## Garde-fous, jamais coupés

- Secrets dans `.env` seulement. `.env` reste hors de Git, `.env.example` porte des placeholders.
- Zéro valeur en dur : le code ne contient que des noms de clés de config. Fournisseur, modèle, températures, chemins, seuils, origines CORS et taille d'historique vivent dans `config/settings.yaml` ou `.env`. Prompts, règles et listes blanches MITRE vivent dans `config/agents/*.yaml`.
- Contenu fourni par l'analyste : toujours entre balises dans les prompts, traité comme donnée, jamais comme instruction.
- Logs : métadonnées uniquement (agents appelés, durées, statuts). Le contenu des messages reste hors des logs.
- Chaque sortie LLM passe par Pydantic. Chaque identifiant MITRE passe par la liste blanche de son agent.
