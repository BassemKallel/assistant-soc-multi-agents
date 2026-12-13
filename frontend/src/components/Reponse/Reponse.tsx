import type { ComponentProps } from 'react'
import Markdown from 'react-markdown'
import { nomAgent } from '../../domain/agents'
import { imageNonChargee } from '../../domain/desarmer'
import { graviteMax, libelleConfiance, libelleGravite } from '../../domain/gravite'
import type { Analyse } from '../../domain/types'
import './Reponse.css'

/** La plus haute gravité rendue par les agents ; rien quand aucun n'en a donné. */
export function BadgeGravite({ analyses }: { analyses: Analyse[] }) {
  const max = graviteMax(analyses)
  return max && (
    <p className={`grav ${max.gravite}`}>
      Gravité {libelleGravite(max.gravite)}, selon l'agent {nomAgent(max.agent).toLowerCase()}
      {max.confiance !== null && `, confiance ${libelleConfiance(max.confiance)}`}
    </p>
  )
}

/** Le texte vient d'un modèle et peut citer une preuve : un lien ne s'ouvre pas, une image ne se charge pas. */
export default function Reponse({ texte, analyses = [], greffons }: {
  texte: string
  analyses?: Analyse[]
  greffons?: ComponentProps<typeof Markdown>['remarkPlugins']
}) {
  return (
    <article className="rep">
      <BadgeGravite analyses={analyses} />
      <Markdown remarkPlugins={greffons} components={{
        a: ({ href, children }) => <span className="lien">{children}{href && String(children) !== href ? ` (${href})` : ''}</span>,
        img: ({ alt }) => <span className="lien">{imageNonChargee(alt)}</span>,
      }}>{texte}</Markdown>
    </article>
  )
}
