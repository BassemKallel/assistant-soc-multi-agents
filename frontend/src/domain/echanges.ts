import type { Analyse, Detail } from './types'

export interface Echange {
  demande: string
  reponse: string | null
  analyses: Analyse[]
}

/** Une demande, ses analyses et sa réponse. Un agent n'analyse une demande qu'une fois. */
// shortcut: rattachement par le texte du message, donc deux demandes identiques peuvent échanger des analyses ;
// à remplacer par un numéro de message si l'API en fournit un.
export function echangesDe(detail: Pick<Detail, 'messages' | 'analyses'>): Echange[] {
  const resultat: Echange[] = []
  for (const m of detail.messages) {
    if (m.role === 'analyste') resultat.push({ demande: m.contenu, reponse: null, analyses: [] })
    else if (resultat.length) resultat.at(-1)!.reponse = m.contenu
  }
  const restantes = [...detail.analyses]
  for (const echange of resultat) {
    for (let i = 0; i < restantes.length; ) {
      const a = restantes[i]
      if (a.demande !== echange.demande) i++
      else if (echange.analyses.some((x) => x.agent === a.agent)) break
      else echange.analyses.push(...restantes.splice(i, 1))
    }
  }
  return resultat
}
