import { echangesDe } from './echanges'
import { libelleConfiance, libelleGravite } from './gravite'
import type { Analyse, Conclusion, Detail, EvenementFlux, Question } from './types'

/** Le traitement en direct de la conversation affichée. */
export interface Vif {
  agents: string[]
  complet: boolean // tous les agents sollicités sont connus
  conclus: Record<string, Conclusion>
  reponse: string | null
  erreur: { type: string; message: string } | null
}

/**
 * Au départ d'un traitement : ce qui est déjà connu du dernier message (reprise ou relance).
 * `ancien` : la progression affichée avant, gardée pour la relance d'un même message.
 */
export function demarrer(detail: Detail, ancien: Vif | null = null): Vif {
  const dernier = echangesDe(detail).at(-1)
  const conclues = dernier && !dernier.reponse ? dernier.analyses : []
  const neuf: Vif = {
    agents: [...new Set([...detail.questions.map((q) => q.agent), ...conclues.map((a) => a.agent)])],
    complet: detail.etat === 'questions', // chaque agent a alors conclu ou pose une question
    conclus: Object.fromEntries(conclues.map((a) => [a.agent, a.enveloppe])),
    reponse: null,
    erreur: null,
  }
  if (detail.etat !== 'a_relancer' || !ancien) return neuf
  // Une relance sur le même message garde les agents déjà annoncés.
  return {
    ...neuf,
    agents: [...new Set([...ancien.agents, ...neuf.agents])],
    complet: ancien.complet,
    conclus: { ...ancien.conclus, ...neuf.conclus },
  }
}

export function suivre(vif: Vif, { nom, donnees }: EvenementFlux): Vif {
  if (nom === 'routage') return { ...vif, agents: donnees.agents, complet: true }
  if (nom === 'agent') return { ...vif, conclus: { ...vif.conclus, [donnees.agent]: donnees } }
  if (nom === 'reponse') return { ...vif, reponse: donnees.contenu }
  if (nom === 'erreur') return { ...vif, erreur: donnees }
  return vif
}

export type Etape = 'cours' | 'fini' | 'question' | 'interrompu' | 'attend'
export interface Carte {
  agent: string
  etape: Etape
  texte: string
  analyse?: Analyse
}

export const estIncomplete = (analyse?: Analyse) => !!analyse?.enveloppe.infos_manquantes.length

export function texteConclusion(c: Conclusion, incomplete: boolean): string {
  if (c.statut === 'hors_perimetre') return 'hors de sa spécialité'
  const gravite = c.gravite ? libelleGravite(c.gravite) : 'gravité non évaluée'
  const confiance = c.confiance === null ? '' : `, confiance ${libelleConfiance(c.confiance)}`
  return `${incomplete ? 'incomplète, ' : ''}${gravite}${confiance}`
}

/** Une carte par agent du tour, puis la synthèse ; aucune carte quand aucun agent n'est sollicité. */
export function cartesDe(analyses: Analyse[], vif: Vif | null, questions: Question[], repondu: boolean): Carte[] {
  const agents = [...new Set([...(vif?.agents ?? []), ...questions.map((q) => q.agent), ...analyses.map((a) => a.agent),
    ...Object.keys(vif?.conclus ?? {})])]
  const cartes = agents.map((agent): Carte => {
    const analyse = analyses.find((a) => a.agent === agent)
    const conclusion = analyse?.enveloppe ?? vif?.conclus[agent]
    if (conclusion) {
      return { agent, etape: 'fini', analyse, texte: texteConclusion(conclusion, estIncomplete(analyse)) }
    }
    if (questions.some((q) => q.agent === agent)) return { agent, etape: 'question', texte: 'attend votre réponse' }
    if (vif && !vif.erreur) return { agent, etape: 'cours', texte: 'analyse en cours' }
    return { agent, etape: 'interrompu', texte: 'interrompu' }
  })
  if (!cartes.length) return []
  const terminee = repondu || !!vif?.reponse
  // S'il peut rester des agents inconnus, rien n'est dit de la synthèse.
  if (vif && !vif.complet && !terminee) return cartes
  const tousFinis = cartes.every((c) => c.etape === 'fini')
  if (terminee) cartes.push({ agent: 'synthese', etape: 'fini', texte: 'terminée' })
  else if (tousFinis && vif && !vif.erreur) cartes.push({ agent: 'synthese', etape: 'cours', texte: 'rédaction en cours' })
  else if (tousFinis) cartes.push({ agent: 'synthese', etape: 'interrompu', texte: 'interrompue' })
  else cartes.push({ agent: 'synthese', etape: 'attend', texte: 'attend les agents' })
  return cartes
}
