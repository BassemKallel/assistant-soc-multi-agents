# LangGraph plutôt que Google ADK pour l'orchestration

L'orchestration multi-agents repose sur LangGraph et non sur Google ADK. Trois raisons ont décidé : le fournisseur LLM doit pouvoir changer par simple configuration (Groq par défaut, Gemini en repli), alors qu'ADK est pensé d'abord pour Gemini ; la clarification a besoin d'un graphe qui se met en pause et reprend au même endroit, ce que `interrupt()` et le checkpointer SQLite offrent nativement ; un graphe explicite se teste et se présente plus facilement dans un rapport universitaire.

## Considered Options

- **Google ADK** : orchestration multi-agents plus « clé en main » et interface de debug intégrée. Écarté parce que son intérêt suppose Gemini et Google Cloud, et que les modèles d'autres fournisseurs passent par LiteLLM.
