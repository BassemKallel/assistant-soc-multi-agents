import type { EvenementFlux } from '../domain/types'

/** Les événements SSE d'une réponse. `EventSource` n'envoie que des GET : on lit le corps du POST soi-même. */
export async function* lireFlux(corps: ReadableStream<Uint8Array>): AsyncGenerator<EvenementFlux> {
  const lecteur = corps.getReader()
  const decodeur = new TextDecoder()
  let tampon = ''
  for (;;) {
    const { value, done } = await lecteur.read()
    if (done) return // un événement inachevé est perdu : le flux a été coupé
    tampon += decodeur.decode(value, { stream: true })
    const paquets = tampon.split(/\r?\n\r?\n/)
    tampon = paquets.pop()!
    for (const paquet of paquets) {
      const nom = /^event: (.*)$/m.exec(paquet)?.[1].trim()
      const donnees = /^data: (.*)$/m.exec(paquet)?.[1]
      if (nom && donnees) yield { nom, donnees: JSON.parse(donnees) }
    }
  }
}
