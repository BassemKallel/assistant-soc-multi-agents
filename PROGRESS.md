# Avancement

## Prochaine action

Créer une clé API Groq sur console.groq.com et une clé Gemini sur aistudio.google.com (≈ 10 min). Ensuite, donner le feu vert pour le jalon J1.

## État : phase d'analyse terminée, implémentation pas commencée

| Jalon | Jour | Preuve que c'est fini | État |
|---|---|---|---|
| J0 Analyse | jeu. 26/11 | Architecture validée, fichiers de pilotage écrits | ✅ |
| J1 Graphe de bout en bout | ven. 27/11 | Un message envoyé par le script en ligne de commande traverse routeur, agents et synthèse, et la réponse s'affiche | ⬜ |
| J2 Sécurité et API | sam. 28/11 | Un scénario avec clarification passe entièrement par curl, avec masquage et restauration | ⬜ |
| J3 Interface et évaluation | dim. 29/11 | Démo complète dans le navigateur, taux de routage mesuré sur Groq et Gemini | ⬜ |
| Rendu | lun. 30/11 | Rapport, démo répétée, code sur GitHub | ⬜ |

## J1 : graphe de bout en bout (≈ 9 h)

- [ ] Squelette du dépôt, `.gitignore`, `.env.example`, config (1 h)
- [ ] Fabrique LLM Groq/Gemini et premier appel réel (30 min)
- [ ] Schémas : décision de routage, enveloppe (30 min)
- [ ] Registre YAML et les 3 fichiers d'agents (2 h)
- [ ] Graphe : routeur, analyse en parallèle, synthèse, réponse directe (2 h 30)
- [ ] SQLite et script en ligne de commande (1 h)
- [ ] Version de LangGraph fixée
- [ ] Rapport : contexte, architecture, choix techniques (1 h 30, le soir)

## J2 : sécurité et API (≈ 9 h)

- [ ] Clarification : nœud de précisions, `interrupt()`, quota, cas parallèle (2 h 30)
- [ ] Masquage et restauration, avec tests (1 h 30)
- [ ] Garde-fou anti-injection (30 min)
- [ ] Listes blanches MITRE et validateur, avec tests (1 h 30)
- [ ] API FastAPI, flux SSE, format des événements fixé (2 h)
- [ ] Rapport : chapitre sécurité (1 h)

## J3 : interface et évaluation (≈ 11 h)

- [ ] React : fil de discussion et progression en direct (2 h)
- [ ] Formulaire de clarification groupé et reprise (1 h 30)
- [ ] Historique des conversations (1 h)
- [ ] 20 scénarios et script d'évaluation, exécutés sur Groq et Gemini (2 h)
- [ ] `docker-compose`, 2 h au maximum
- [ ] README (30 min)
- [ ] Rapport : résultats et perspectives (2 h, le soir)

## Journal

- 2026-11-26 : analyse et planification terminées en cinq vagues de questions. Décisions dans `ARCHITECTURE.md`, glossaire dans `CONTEXT.md`, ADR 0001 et 0002 écrits.
- 2026-11-26 : `AGENTS.md` complété (clean code, évolutivité, zéro valeur en dur, refactoring à chaque tâche).
