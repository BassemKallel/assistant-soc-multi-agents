import { useState } from 'react'
import { nomAgent } from '../../domain/agents'
import type { Carte } from '../../domain/progression'
import DetailAnalyse from '../DetailAnalyse/DetailAnalyse'
import './CartesAgents.css'

/** Une carte par agent puis la synthèse ; un clic sur un agent qui a conclu ouvre le détail de son analyse. */
export default function CartesAgents({ cartes }: { cartes: Carte[] }) {
  const [ouverte, setOuverte] = useState<string | null>(null)
  const detail = cartes.find((c) => c.agent === ouverte)?.analyse
  if (!cartes.length) return null
  return (
    <>
      <div className="agents" aria-live="polite">
        {cartes.map((c) => {
          const contenu = <><b>{nomAgent(c.agent)}</b><small>{c.texte}</small><span className={`barre ${c.etape}`}><i /></span></>
          return c.analyse ? (
            <button key={c.agent} className="agent" aria-expanded={ouverte === c.agent}
              onClick={() => setOuverte(ouverte === c.agent ? null : c.agent)}>
              {contenu}<em>{ouverte === c.agent ? 'Masquer le détail' : 'Voir le détail'}</em>
            </button>
          ) : <div key={c.agent} className="agent">{contenu}</div>
        })}
      </div>
      {detail && <DetailAnalyse analyse={detail} />}
    </>
  )
}
