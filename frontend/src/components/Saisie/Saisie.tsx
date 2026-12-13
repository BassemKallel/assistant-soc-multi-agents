import { useState } from 'react'
import Icone from '../Icone/Icone'
import './Saisie.css'

/** `envoyer` rend vrai quand la demande est acceptée : le texte n'est effacé qu'à ce moment. */
export default function Saisie({ bloquee, note, envoyer, initial = '' }: {
  bloquee: boolean; note: string; envoyer: (texte: string) => Promise<boolean>; initial?: string
}) {
  const [texte, setTexte] = useState(initial)
  const pret = !bloquee && texte.trim() !== ''
  async function partir() {
    if (pret && (await envoyer(texte.trim()))) setTexte('')
  }
  return (
    <form className="boite" onSubmit={(e) => { e.preventDefault(); partir() }}>
      <div className="int">
        <textarea aria-label="Message" placeholder="Décrivez un incident ou collez des journaux" value={texte} rows={2}
          disabled={bloquee} onChange={(e) => setTexte(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); partir() } }} />
        <button className="rond" aria-label="Analyser" disabled={!pret}><Icone nom="fleche" /></button>
      </div>
      <p className="note">{note}</p>
    </form>
  )
}
