import { useState } from 'react'
import Alerte from '../../components/Alerte/Alerte'
import Icone from '../../components/Icone/Icone'
import Saisie from '../../components/Saisie/Saisie'
import config from '../../config.json'
import { useConversationAffichee } from '../../hooks/useConversation'
import './Accueil.css'

export default function Accueil() {
  const { envoyer, envoi, probleme } = useConversationAffichee()
  const [exemple, setExemple] = useState('')
  return (
    <div className="defile">
      <Alerte message={probleme} />
      <section className="accueil colonne">
        <div className="orbe" aria-hidden="true"><i /><i /><i /></div>
        <h1><span>Bonjour</span>Quel incident analysons-nous ?</h1>
        <Saisie key={exemple} initial={exemple} bloquee={envoi} envoyer={envoyer}
          note="Ctrl + Entrée pour envoyer. Utilisez des données fictives pour la démonstration." />
        <div className="cartes">
          {config.exemples.map((e) => (
            <button key={e.titre} className="carte" onClick={() => setExemple(e.message)}>
              <Icone nom={e.icone} /><b>{e.titre}</b><span>{e.resume}</span>
            </button>
          ))}
        </div>
      </section>
    </div>
  )
}
