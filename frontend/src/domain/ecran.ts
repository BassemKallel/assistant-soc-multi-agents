// Ce que montre l'écran d'une conversation : toutes les règles liées à son état sont ici.

import { echangesDe, type Echange } from './echanges'
import { cartesDe, demarrer, type Carte, type Vif } from './progression'
import { aUnRapport } from './rapport'
import type { Detail, Question } from './types'

export interface Ecran {
  echanges: (Echange & { cartes: Carte[]; rapport: boolean })[]
  questions: Question[] // à poser maintenant
  attente: boolean // un traitement s'exécute sans que ses agents soient connus
  interruption: string | null // message à montrer avec « Relancer »
  saisie: { bloquee: boolean; note: string }
}

const ARRET_SANS_MESSAGE = "Le traitement ne s'est pas terminé. Relancez : le travail déjà fait est gardé."

function note(detail: Detail, enCours: boolean): string {
  if (enCours) return "Analyse en cours : vous pourrez écrire dès qu'elle sera terminée."
  if (detail.etat === 'questions') return 'Répondez aux questions ci-dessus, ou continuez sans répondre.'
  if (detail.etat === 'a_relancer') return "Relancez l'analyse avant d'envoyer un nouveau message."
  return 'Ctrl + Entrée pour envoyer.'
}

/** `actif` : l'interface lit en ce moment le flux de cette conversation. */
export function ecranDe(detail: Detail, vif: Vif | null, actif: boolean): Ecran {
  const enCours = actif || detail.etat === 'en_cours'
  const arretee = detail.etat === 'a_relancer' && !actif
  const arret = vif?.erreur?.message ?? ARRET_SANS_MESSAGE
  // Rouverte pendant son traitement : pas de flux à lire, seulement ce que l'API a déjà enregistré.
  let direct = !vif && detail.etat === 'en_cours' ? demarrer(detail) : vif
  // Arrêtée sans événement « erreur » (flux coupé) : plus aucun agent n'est en cours.
  if (arretee && direct) direct = { ...direct, erreur: { type: 'arret', message: arret } }
  const echanges = echangesDe(detail).map((echange, i, tous) => {
    const dernier = i === tous.length - 1
    const progression = dernier ? direct : null
    return {
      ...echange,
      reponse: echange.reponse ?? progression?.reponse ?? null,
      rapport: aUnRapport(echange), // sur la réponse enregistrée, pas sur celle lue en direct
      cartes: cartesDe(echange.analyses, progression, dernier && !actif ? detail.questions : [], !!echange.reponse),
    }
  })
  return {
    echanges,
    questions: detail.etat === 'questions' && !actif ? detail.questions : [],
    attente: enCours && !vif?.agents.length,
    interruption: arretee ? arret : null,
    saisie: { bloquee: enCours || detail.etat !== 'terminee', note: note(detail, enCours) },
  }
}
