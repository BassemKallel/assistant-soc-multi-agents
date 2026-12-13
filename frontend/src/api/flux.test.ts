import { describe, expect, it } from 'vitest'
import type { EvenementFlux } from '../domain/types'
import { lireFlux } from './flux'

function corps(...morceaux: string[]): ReadableStream<Uint8Array> {
  const encodeur = new TextEncoder()
  return new ReadableStream({
    start(c) {
      morceaux.forEach((m) => c.enqueue(encodeur.encode(m)))
      c.close()
    },
  })
}

async function tous(flux: ReadableStream<Uint8Array>) {
  const recus: EvenementFlux[] = []
  for await (const e of lireFlux(flux)) recus.push(e)
  return recus
}

describe('lireFlux', () => {
  it('lit les événements coupés au milieu, ignore les commentaires de maintien', async () => {
    const recus = await tous(corps('event: rou', 'tage\ndata: {"agents": ["web"]}\n\n: ping\n\nev',
      'ent: fin\r\ndata: {"etat":"terminee"}\r\n\r\n'))
    expect(recus).toEqual([
      { nom: 'routage', donnees: { agents: ['web'] } },
      { nom: 'fin', donnees: { etat: 'terminee' } },
    ])
  })

  it("recolle un caractère accentué coupé entre deux paquets", async () => {
    const octets = new TextEncoder().encode('event: reponse\ndata: {"contenu":"é"}\n\n')
    const coupe = octets.indexOf(0xc3) + 1
    const flux = new ReadableStream<Uint8Array>({
      start(c) { c.enqueue(octets.slice(0, coupe)); c.enqueue(octets.slice(coupe)); c.close() },
    })
    expect((await tous(flux))[0].donnees.contenu).toBe('é')
  })

  it("ne rend pas un événement coupé avant sa fin", async () => {
    expect(await tous(corps('event: fin\ndata: {"etat":'))).toEqual([])
  })
})
