// Ce que le rapport reprend d'une analyse, et sous quelle forme (ARCHITECTURE.md §9).

import { desarmer, type Noeud } from './desarmer'
import type { Echange } from './echanges'
import type { Analyse } from './types'

const SECRET_CACHE = '[secret masqué]'
// Tient la place d'un secret dans un texte Markdown : « [secret masqué]: … » y serait une définition, invisible.
const PLACE_DU_SECRET = String.fromCharCode(0xe000)

/** Une demande a un rapport quand sa réponse est là et que des agents l'ont analysée. */
export const aUnRapport = (echange: Echange) => !!echange.reponse && echange.analyses.length > 0

const echapper = (t: string) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

/**
 * Chaque apparition d'un secret, même collée à d'autres caractères : mieux vaut cacher trop. Seule exception, un
 * secret fait de minuscules seules (un mot courant) ne coupe pas un mot qui le contient.
 */
export function cacherSecrets(texte: string, secrets: string[], remplacement = SECRET_CACHE): string {
  // Une seule expression, les plus longues d'abord : un remplacement n'est jamais relu.
  const motifs = secrets.filter(Boolean).sort((a, b) => b.length - a.length).map((s) =>
    /^\p{Ll}+$/u.test(s) ? `(?<![\\p{L}\\p{M}])${s}(?![\\p{L}\\p{M}])` : echapper(s))
  return motifs.length ? texte.replace(new RegExp(motifs.join('|'), 'gu'), () => remplacement) : texte
}

/** Les secrets d'un texte Markdown, à finir avec `greffonSecretsCaches` à l'affichage. */
export const cacherDansLeMarkdown = (markdown: string, secrets: string[]) =>
  cacherSecrets(markdown, secrets, PLACE_DU_SECRET)

export function greffonSecretsCaches() {
  const ecrire = (n: Noeud) => {
    if (n.value !== undefined) n.value = n.value.replaceAll(PLACE_DU_SECRET, SECRET_CACHE)
    n.children?.forEach(ecrire)
  }
  return (arbre: unknown) => ecrire(arbre as Noeud)
}

/** La façon d'écrire un texte simple dans le rapport : secrets cachés d'abord, puis adresses désarmées. */
export const redacteur = (secrets: string[]) => (texte: string) => desarmer(cacherSecrets(texte, secrets))

/** Une copie de l'analyse, chaque texte réécrit. Les catégories des outils sont des mots du code : intactes. */
export function analysePourRapport(analyse: Analyse, ecrire: (texte: string) => string): Analyse {
  const { enveloppe: e } = analyse
  return {
    ...analyse,
    tache: ecrire(analyse.tache),
    precisions: analyse.precisions.map((p) => ({ question: ecrire(p.question), reponse: p.reponse && ecrire(p.reponse) })),
    outils: analyse.outils?.map((o) => ({
      ...o,
      donnees: { ...o.donnees, adresses: o.donnees.adresses?.map((a) => ({ ...a, adresse: ecrire(a.adresse) })) },
    })),
    enveloppe: {
      ...e,
      constats: e.constats.map(ecrire),
      recommandations: e.recommandations.map(ecrire),
      infos_manquantes: e.infos_manquantes.map(ecrire),
    },
  }
}
