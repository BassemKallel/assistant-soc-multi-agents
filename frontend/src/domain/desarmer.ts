// Désarmer les adresses d'un texte destiné à un document : un lecteur PDF rend cliquable ce qui ressemble à un lien.
// shortcut: un nom de domaine écrit seul reste tel quel (désarmer tout mot à point abîmerait noms de fichiers et
// versions) ; à ajouter si un lecteur PDF les rend cliquables.

// Sans limite de mot ni hôte exigé : « _http://… » comme « http:// <hôte> » doivent perdre leur schéma cliquable.
const ADRESSE = /(https?|ftps|sftp|ftp):\/\/([^\s/?#"'<>]*)/gi
const SCHEMAS: Record<string, string> = { http: 'hxxp', https: 'hxxps', ftp: 'fxp', ftps: 'fxps', sftp: 'sfxp' }
const WWW = /(?<![\p{L}\p{N}-])www\.[^\s/?#"'<>]+/giu
// Part du « @ », quoi qui le précède : rapide sur un long bloc, et sûr si le début de l'adresse a été caché.
const DOMAINE_APRES_AROBASE = /@((?:[\p{L}\p{M}\p{N}-]+\.)+[\p{L}\p{M}\p{N}-]+)/gu
const IPV4 = /^(\d{1,3}\.){3}\d{1,3}(?!\.?[\p{L}\p{N}-])/u

/** Désarme les points entre deux parties d'un nom, jamais la ponctuation finale. Une adresse IP reste exacte. */
const desarmerPoints = (hote: string) => (IPV4.test(hote) ? hote : hote.replace(/\.(?=[\p{L}\p{M}\p{N}-])/gu, '[.]'))

function autorite(texte: string): string {
  const arobase = texte.lastIndexOf('@') // avant lui, un faux nom de domaine peut tromper le lecteur
  const hote = desarmerPoints(texte.slice(arobase + 1))
  return arobase < 0 ? hote : `${desarmerPoints(texte.slice(0, arobase))}[@]${hote}`
}

export function desarmer(texte: string): string {
  return texte
    .replace(ADRESSE, (_, schema: string, suite: string) => `${SCHEMAS[schema.toLowerCase()]}://${autorite(suite)}`)
    .replace(WWW, desarmerPoints)
    .replace(DOMAINE_APRES_AROBASE, (_, domaine: string) => `[@]${desarmerPoints(domaine)}`)
}

export const imageNonChargee = (alt?: string | null) => `[image non chargée${alt ? ` : ${alt}` : ''}]`

export interface Noeud {
  type: string
  value?: string
  url?: string
  alt?: string | null
  label?: string | null
  identifier?: string
  children?: Noeud[]
}

const texteDe = (n: Noeud): string => n.value ?? (n.children ?? []).map(texteDe).join('')
const noeudTexte = (value: string): Noeud => ({ type: 'text', value })
const BLOCS_DE_TEXTE = new Set(['paragraph', 'heading', 'tableCell'])

/** Remplace liens, images et définitions par du texte, adresses encore telles quelles. */
function sansLiens(racine: Noeud): void {
  const definitions = new Map<string, string>()
  const citees = new Set<string>()
  const relever = (n: Noeud) => {
    if (n.type === 'definition') definitions.set(n.identifier!, n.url!)
    else if (n.identifier) citees.add(n.identifier)
    n.children?.forEach(relever)
  }
  const remplacer = (n: Noeud): Noeud[] => {
    if (n.type === 'definition') {
      // Jamais citée, elle disparaîtrait de l'écran avec son adresse.
      return citees.has(n.identifier!) ? []
        : [{ type: 'paragraph', children: [noeudTexte(`${n.label ?? n.identifier} : ${n.url}`)] }]
    }
    const enfants = n.children?.flatMap(remplacer)
    const url = n.url ?? definitions.get(n.identifier ?? '') ?? ''
    if (n.type === 'link' || n.type === 'linkReference') {
      const libelle = texteDe({ ...n, children: enfants })
      return [url, url.replace(/^mailto:/i, '')].includes(libelle) ? enfants! : [...enfants!, noeudTexte(` (${url})`)]
    }
    if (n.type === 'image' || n.type === 'imageReference') return [noeudTexte(`${imageNonChargee(n.alt)} (${url})`)]
    return [enfants ? { ...n, children: enfants } : n]
  }
  relever(racine)
  racine.children = racine.children!.flatMap(remplacer)
}

function desarmerArbre(n: Noeud): Noeud {
  if (n.value !== undefined) return { ...n, value: desarmer(n.value) }
  const ecrit = n.children ? { ...n, children: n.children.map(desarmerArbre) } : n
  if (!BLOCS_DE_TEXTE.has(n.type)) return ecrit
  // La mise en forme coupe parfois une adresse en morceaux, que l'écran recolle : le bloc entier fait foi.
  const entier = desarmer(texteDe(n))
  return texteDe(ecrit) === entier ? ecrit : { ...n, children: [noeudTexte(entier)] }
}

/**
 * Greffon Markdown : plus aucun lien ni image, et tout texte désarmé. Il travaille sur l'arbre, car désarmer le
 * texte source ferait disparaître l'adresse d'un lien, et laisserait passer une adresse écrite en entités HTML.
 */
export function greffonDesarmement() {
  return (arbre: unknown) => {
    const racine = arbre as Noeud
    sansLiens(racine)
    racine.children = racine.children!.map(desarmerArbre)
  }
}
