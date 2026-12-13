// Les routes d'ARCHITECTURE.md §9.
import type { Conversation, Detail, EvenementFlux } from '../domain/types'
import { appeler } from './client'
import { lireFlux } from './flux'

export type Flux = AsyncGenerator<EvenementFlux>

// L'identifiant vient de l'adresse du navigateur : encodé, il ne peut pas désigner une autre route.
const route = (id: string) => `/conversations/${encodeURIComponent(id)}`

export const lister = async (): Promise<Conversation[]> => (await appeler('/conversations')).json()
export const lire = async (id: string): Promise<Detail> => (await appeler(route(id))).json()
export const creer = async (): Promise<Conversation> => (await appeler('/conversations', undefined, 'POST')).json()

/** Rend le flux une fois la demande acceptée : un refus est levé avant. */
async function demander(chemin: string, corps?: unknown): Promise<Flux> {
  const reponse = await appeler(chemin, corps, 'POST')
  return lireFlux(reponse.body!)
}

export const envoyer = (id: string, contenu: string) => demander(`${route(id)}/messages`, { contenu })
export const reprendre = (id: string, reponses: Record<string, (string | null)[]>) =>
  demander(`${route(id)}/resume`, { reponses })
export const relancer = (id: string) => demander(`${route(id)}/relancer`)
