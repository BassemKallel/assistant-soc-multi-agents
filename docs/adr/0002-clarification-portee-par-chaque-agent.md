# La clarification est portée par chaque agent, pas par l'orchestrateur

Chaque agent interrompt lui-même le graphe pour poser sa clarification à l'analyste. Il n'existe pas de point unique qui regrouperait les questions. Ce choix garde chaque agent autonome et simple à décrire en YAML. Il a une conséquence : plusieurs agents lancés en parallèle peuvent interrompre dans la même étape, et l'interface affiche alors leurs questions groupées, une par agent.

## Considered Options

- **Clarification centralisée dans l'orchestrateur** : les agents renvoient leurs informations manquantes, l'orchestrateur fusionne et pose une seule question. Plus propre pour l'analyste, mais elle ajoute une logique de fusion jugée trop coûteuse pour le MVP. Elle reste dans les perspectives.

## Consequences

- Une clarification au plus par agent, pour éviter les boucles de questions.
- Les questions en doublon entre agents (« quel OS ? » posé deux fois) restent possibles dans le MVP.
