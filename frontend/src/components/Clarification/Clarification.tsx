import { useState } from 'react'
import { nomAgent } from '../../domain/agents'
import type { Question } from '../../domain/types'
import './Clarification.css'

export default function Clarification({ questions, repondre, bloquee }: {
  questions: Question[]; bloquee: boolean; repondre: (r: Record<string, (string | null)[]>) => void
}) {
  const [textes, setTextes] = useState<Record<string, string>>({})
  const cle = (id: string, i: number) => `${id}/${i}`
  const reponses = (lire: (id: string, i: number) => string | null) =>
    Object.fromEntries(questions.map((q) => [q.id, q.questions.map((_, i) => lire(q.id, i))]))
  const plusieurs = questions.flatMap((q) => q.questions).length > 1
  return (
    <form className="q" onSubmit={(e) => { e.preventDefault(); repondre(reponses((id, i) => textes[cle(id, i)]?.trim() || null)) }}>
      {questions.map((q) => (
        <fieldset key={q.id} disabled={bloquee}>
          <legend>L'agent {nomAgent(q.agent).toLowerCase()} a besoin {q.questions.length > 1 ? 'de précisions' : "d'une précision"}</legend>
          {q.questions.map((question, i) => (
            <label key={i}>{question}
              <textarea rows={2} placeholder="Laissez vide si vous n'avez pas l'information"
                value={textes[cle(q.id, i)] ?? ''} onChange={(e) => setTextes({ ...textes, [cle(q.id, i)]: e.target.value })} />
            </label>
          ))}
        </fieldset>
      ))}
      <div className="actions">
        <button className="prim" disabled={bloquee}>{plusieurs ? 'Envoyer les réponses' : 'Envoyer la réponse'}</button>
        <button type="button" className="sec" disabled={bloquee} onClick={() => repondre(reponses(() => null))}>Continuer sans répondre</button>
      </div>
    </form>
  )
}
