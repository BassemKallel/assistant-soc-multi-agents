import { nomAgent, separerHypotheses } from '../../domain/agents'
import { lignesOutil } from '../../domain/outils'
import type { Analyse } from '../../domain/types'
import './DetailAnalyse.css'

const Liste = ({ titre, lignes }: { titre: string; lignes: string[] }) =>
  lignes.length ? <><h3>{titre}</h3><ul>{lignes.map((l, i) => <li key={i}>{l}</li>)}</ul></> : null

/** `avecDonnees` : montrer la tâche et les questions, qui reprennent ce que l'analyste a saisi. */
export default function DetailAnalyse({ analyse, avecDonnees = true }: { analyse: Analyse; avecDonnees?: boolean }) {
  const { agent, tache, precisions, outils, enveloppe: e } = analyse
  const { observes, hypotheses } = separerHypotheses(e.constats)
  return (
    <section className="detail" aria-label={`Détail de l'agent ${nomAgent(agent)}`}>
      {avecDonnees && <><h3>Tâche confiée par le routeur</h3><p>{tache}</p></>}
      {avecDonnees && precisions.length > 0 && <><h3>Questions posées</h3>
        <ul>{precisions.map((p, i) => <li key={i}>{p.question} <b>{p.reponse ?? 'information non fournie'}</b></li>)}</ul></>}
      {/* À part des constats : le code l'a établi, pas le modèle. */}
      <Liste titre="Vérifications des outils (faites par le code, pas par le modèle)" lignes={(outils ?? []).flatMap(lignesOutil)} />
      <Liste titre="Constats" lignes={observes} />
      <Liste titre="Hypothèses" lignes={hypotheses} />
      <Liste titre="Recommandations" lignes={e.recommandations} />
      <Liste titre="Informations manquantes" lignes={e.infos_manquantes} />
      {e.references.length > 0 && <><h3>Références</h3><p>{e.references.map((r) => <span className="ref" key={r}>{r}</span>)}</p></>}
    </section>
  )
}
