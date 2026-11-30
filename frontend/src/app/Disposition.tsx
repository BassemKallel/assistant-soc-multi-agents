import { Outlet, useLocation, useMatch, useNavigate } from 'react-router'
import Historique from '../components/Historique/Historique'
import Icone from '../components/Icone/Icone'
import { useConversation } from '../hooks/useConversation'
import './Disposition.css'

/**
 * Ce qui reste à l'écran d'une page à l'autre. L'état de la conversation vit ici et non dans une page :
 * au premier message, le passage à l'adresse de la conversation couperait sinon le flux en direct.
 */
export default function Disposition() {
  const adresse = useMatch('/conversations/:id')?.params.id ?? null
  const { key: visite } = useLocation()
  const naviguer = useNavigate()
  const conversation = useConversation(adresse, visite, (id) => naviguer(`/conversations/${id}`))
  const { liste, detail } = conversation
  return (
    <div className="app">
      <Historique liste={liste} />
      <main className="panneau">
        <header className="haut">
          <span className="titre">{adresse && detail ? (detail.titre ?? detail.messages[0]?.contenu) : ''}</span>
          {/* shortcut: texte fixe, qui ne dit pas ce qui a été masqué ; à relier à l'API si elle l'expose. */}
          <span className="pastille"><Icone nom="bouclier" />IP et secrets reconnus masqués</span>
        </header>
        <Outlet context={conversation} />
      </main>
    </div>
  )
}
