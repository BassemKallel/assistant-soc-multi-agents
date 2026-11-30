import { useEffect, useRef } from 'react'
import { Link, useParams } from 'react-router'
import Alerte from '../../components/Alerte/Alerte'
import CartesAgents from '../../components/CartesAgents/CartesAgents'
import Clarification from '../../components/Clarification/Clarification'
import Interruption from '../../components/Interruption/Interruption'
import Reponse from '../../components/Reponse/Reponse'
import Saisie from '../../components/Saisie/Saisie'
import { ecranDe } from '../../domain/ecran'
import { useConversationAffichee } from '../../hooks/useConversation'
import './Conversation.css'

export default function Conversation() {
  const { id } = useParams()
  const { detail, vif, actif, envoi, probleme, envoyer, repondre, relancer } = useConversationAffichee()
  const fin = useRef<HTMLDivElement>(null)

  // Le bas du fil suit la progression, pas la lecture d'un détail d'agent.
  // Accolades : dans Edge et Chrome récents, scrollIntoView rend une promesse, que React prendrait pour un nettoyage.
  useEffect(() => { fin.current?.scrollIntoView?.({ block: 'end' }) }, [detail?.messages.length, detail?.etat, vif?.erreur])

  // Juste après un changement d'adresse, le détail est encore celui de la conversation quittée.
  if (detail?.id !== id) {
    return (
      <div className="defile">
        <Alerte message={probleme} />
        <div className="colonne">
          {probleme ? <Link to="/">Revenir à l'accueil</Link> : <p className="attente" role="status">Chargement…</p>}
        </div>
      </div>
    )
  }
  const ecran = ecranDe(detail!, vif, actif)
  return (
    <>
      <div className="defile">
        <Alerte message={probleme} />
        <section className="colonne">
          {ecran.echanges.map((e, i) => (
            <div key={`${detail!.id}/${i}`} className="tour">
              <div className="moi">{e.demande}</div>
              <CartesAgents cartes={e.cartes} />
              {e.reponse && <Reponse texte={e.reponse} analyses={e.analyses} />}
              {e.rapport && (
                // Nouvel onglet : le fil, et un traitement en cours, restent en place.
                <Link className="sec vers-rapport" to={`/conversations/${detail!.id}/rapport/${i + 1}`} target="_blank" rel="noopener">
                  Rapport PDF
                </Link>
              )}
            </div>
          ))}
          {ecran.questions.length > 0 && (
            <Clarification key={ecran.questions.map((q) => q.id).join()} questions={ecran.questions} bloquee={envoi} repondre={repondre} />
          )}
          {ecran.attente && <p className="attente" role="status">Analyse en cours…</p>}
          {ecran.interruption && <Interruption message={ecran.interruption} bloquee={envoi} relancer={relancer} />}
          <div ref={fin} />
        </section>
      </div>
      <footer className="pied"><div className="colonne">
        <Saisie key={detail!.id} bloquee={ecran.saisie.bloquee || envoi} note={ecran.saisie.note} envoyer={envoyer} />
      </div></footer>
    </>
  )
}
