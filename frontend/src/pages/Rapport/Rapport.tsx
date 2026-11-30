import { useEffect, useState } from 'react'
import { useParams } from 'react-router'
import { messageDe } from '../../api/client'
import { lire } from '../../api/conversations'
import Alerte from '../../components/Alerte/Alerte'
import { echangesDe } from '../../domain/echanges'
import { aUnRapport } from '../../domain/rapport'
import type { Detail } from '../../domain/types'
import Controles from './Controles'
import Document from './Document'
import './Rapport.css'

const Empeche = ({ raison }: { raison: string }) => <main className="rapport"><Alerte message={raison} /></main>

/** Le rapport d'une demande, mis en forme à partir de ce que l'API a enregistré : aucun appel au modèle. */
export default function Rapport() {
  const { id, numero } = useParams()
  const [detail, setDetail] = useState<Detail | null>(null)
  const [probleme, setProbleme] = useState<string | null>(null)
  const [avecMessage, setAvecMessage] = useState(false)
  const [creation] = useState(() => new Date())

  useEffect(() => {
    lire(id!).then(setDetail).catch((e) => setProbleme(messageDe(e)))
  }, [id])

  // Le titre de la page nomme le fichier PDF : générique, car le titre d'une conversation reprend le message.
  useEffect(() => {
    const ancien = document.title
    // « sv-SE » écrit la date locale en AAAA-MM-JJ.
    document.title = `rapport-soc-${creation.toLocaleDateString('sv-SE')}`
    return () => { document.title = ancien }
  }, [creation])

  if (probleme) return <Empeche raison={probleme} />
  if (!detail) return <main className="rapport"><p role="status">Chargement…</p></main>
  // Sans cette liste (API pas redémarrée), les secrets ne seraient pas cachés : pas de rapport.
  if (!Array.isArray(detail.secrets)) {
    return <Empeche raison="L'API ne donne pas la liste des secrets. Redémarrez le backend, puis rechargez cette page." />
  }
  const echanges = echangesDe(detail)
  const echange = /^[1-9]\d*$/.test(numero!) ? echanges[Number(numero) - 1] : undefined
  if (!echange || !aUnRapport(echange)) {
    return <Empeche raison="Aucun rapport pour cette adresse : la demande n'existe pas ou aucun agent ne l'a analysée." />
  }
  const identiques = echanges.filter((e) => e.demande === echange.demande).length > 1

  return (
    <main className="rapport">
      <Controles avecMessage={avecMessage} changer={setAvecMessage} />
      {identiques && <Alerte message="Cette conversation contient plusieurs demandes identiques : vérifiez que les sections des agents sont bien celles de cette demande." />}
      <Document echange={echange} secretsConnus={detail.secrets} avecMessage={avecMessage} creation={creation} />
    </main>
  )
}
