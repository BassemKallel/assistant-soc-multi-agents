import type { Analyse, Gravite } from './types'

const GRAVITES: Gravite[] = ['faible', 'moyenne', 'elevee', 'critique']
export const libelleGravite = (g: Gravite) => ({ faible: 'faible', moyenne: 'moyenne', elevee: 'élevée', critique: 'critique' })[g]
export const libelleConfiance = (c: number) => c.toLocaleString('fr-FR')

export function graviteMax(analyses: Analyse[]): { gravite: Gravite; agent: string; confiance: number | null } | null {
  let max: ReturnType<typeof graviteMax> = null
  for (const { enveloppe: e } of analyses) {
    if (e.gravite && (!max || GRAVITES.indexOf(e.gravite) > GRAVITES.indexOf(max.gravite))) {
      max = { gravite: e.gravite, agent: e.agent, confiance: e.confiance }
    }
  }
  return max
}
