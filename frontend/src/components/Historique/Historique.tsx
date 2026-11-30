import { Link, NavLink } from 'react-router'
import { grouperParJour } from '../../domain/historique'
import type { Conversation } from '../../domain/types'
import Icone from '../Icone/Icone'
import './Historique.css'

export default function Historique({ liste }: { liste: Conversation[] }) {
  return (
    <nav className="cote" aria-label="Conversations">
      <div className="marque"><span className="logo" aria-hidden="true" />Assistant SOC</div>
      <Link className="nouv" to="/"><Icone nom="plus" />Nouvelle analyse</Link>
      {grouperParJour(liste).map(([jour, conversations]) => (
        <div className="groupe" key={jour}>
          <h2>{jour}</h2>
          {conversations.map((c) => (
            <NavLink key={c.id} to={`/conversations/${c.id}`} title={c.titre ?? undefined}
              className={({ isActive }) => (isActive ? 'actif' : '')}>{c.titre ?? 'Sans titre'}</NavLink>
          ))}
        </div>
      ))}
    </nav>
  )
}
