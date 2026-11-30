import Markdown from 'react-markdown'
import { nomAgent } from '../../domain/agents'
import { graviteMax, libelleConfiance, libelleGravite } from '../../domain/gravite'
import type { Analyse } from '../../domain/types'
import './Reponse.css'

/** Le texte vient d'un modèle et peut citer une preuve : un lien ne s'ouvre pas, une image ne se charge pas. */
export default function Reponse({ texte, analyses = [] }: { texte: string; analyses?: Analyse[] }) {
  const max = graviteMax(analyses)
  return (
    <article className="rep">
      {max && (
        <p className={`grav ${max.gravite}`}>
          Gravité {libelleGravite(max.gravite)}, selon l'agent {nomAgent(max.agent).toLowerCase()}
          {max.confiance !== null && `, confiance ${libelleConfiance(max.confiance)}`}
        </p>
      )}
      <Markdown components={{
        a: ({ href, children }) => <span className="lien">{children}{href && String(children) !== href ? ` (${href})` : ''}</span>,
        img: ({ alt }) => <span className="lien">[image non chargée{alt ? ` : ${alt}` : ''}]</span>,
      }}>{texte}</Markdown>
    </article>
  )
}
