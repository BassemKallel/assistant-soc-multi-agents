import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import Reponse from '../components/Reponse/Reponse'
import type { Detail } from '../domain/types'
import Routage from './Routage'

const C = { id: 'c1', titre: 'Mail bizarre', creee_le: new Date().toISOString() }
let detail: Detail
let envois: { chemin: string; corps: any }[]
let flux: Record<string, string | ReadableStream<Uint8Array>>

const sse = (...evenements: [string, unknown][]) =>
  evenements.map(([nom, d]) => `event: ${nom}\ndata: ${JSON.stringify(d)}\n\n`).join('')

/** Un flux que le test alimente lui-même, comme un traitement qui dure. */
function fluxOuvert() {
  let controleur!: ReadableStreamDefaultController<Uint8Array>
  const corps = new ReadableStream<Uint8Array>({ start: (c) => void (controleur = c) })
  return {
    corps,
    emettre: (...e: [string, unknown][]) => controleur.enqueue(new TextEncoder().encode(sse(...e))),
    fermer: () => controleur.close(),
  }
}

beforeEach(() => {
  // Comme dans Edge et Chrome récents : jsdom n'a pas cette méthode, et une promesse rendue par un effet plantait l'interface.
  Element.prototype.scrollIntoView = (() => Promise.resolve()) as never
  detail = { ...C, etat: 'terminee', messages: [], questions: [], analyses: [], secrets: [] }
  envois = []
  flux = {}
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
    const chemin = new URL(url).pathname
    if (init.method !== 'POST') {
      if (chemin === '/conversations') return Response.json([C])
      return chemin === '/conversations/c1' ? Response.json(detail) : Response.json({}, { status: 404 })
    }
    if (chemin === '/conversations') return Response.json(C, { status: 201 })
    envois.push({ chemin, corps: init.body ? JSON.parse(init.body as string) : null })
    return new Response(flux[chemin.split('/').pop()!])
  }))
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const Adresse = () => <output data-testid="adresse">{useLocation().pathname}</output>
const afficher = (adresse = '/') =>
  render(<MemoryRouter initialEntries={[adresse]}><Routage /><Adresse /></MemoryRouter>)
const adresse = () => screen.getByTestId('adresse').textContent

const QUESTIONS = [{ id: 'q1', agent: 'phishing', questions: ['Quel expéditeur ?', 'Quel lien ?'] }]
const saisie = () => screen.getByLabelText('Message') as HTMLTextAreaElement

async function ouvrir() {
  afficher()
  await userEvent.click(await screen.findByRole('link', { name: 'Mail bizarre' }))
}

it('un premier message crée la conversation, puis affiche la réponse', async () => {
  flux.messages = sse(['routage', { type_demande: 'salutation', agents: [] }], ['reponse', { contenu: 'Bonjour !' }],
    ['fin', { etat: 'terminee', questions: [] }])
  afficher()
  await userEvent.type(saisie(), 'Salut')
  detail.messages = [{ role: 'analyste', contenu: 'Salut' }, { role: 'assistant', contenu: 'Bonjour !' }]
  await userEvent.click(screen.getByRole('button', { name: 'Analyser' }))

  expect(await screen.findByText('Bonjour !')).toBeTruthy()
  expect(envois).toEqual([{ chemin: '/conversations/c1/messages', corps: { contenu: 'Salut' } }])
})

it("au premier message, l'adresse change et la progression en direct continue", async () => {
  const direct = fluxOuvert()
  flux.messages = direct.corps
  afficher()
  await userEvent.type(saisie(), 'Salut')
  await userEvent.click(screen.getByRole('button', { name: 'Analyser' }))
  await waitFor(() => expect(adresse()).toBe('/conversations/c1'))

  direct.emettre(['routage', { type_demande: 'analyse', agents: ['web'] }])
  expect(await screen.findByText('analyse en cours')).toBeTruthy()
  direct.emettre(['reponse', { contenu: 'Réponse en direct' }])
  expect(await screen.findByText('Réponse en direct')).toBeTruthy()
  expect(saisie().disabled).toBe(true)
  detail.messages = [{ role: 'analyste', contenu: 'Salut' }, { role: 'assistant', contenu: 'Réponse en direct' }]
  direct.fermer()
  await waitFor(() => expect(saisie().disabled).toBe(false))
})

it("quitter une conversation pendant son traitement n'écrit rien sur l'accueil", async () => {
  const direct = fluxOuvert()
  flux.messages = direct.corps
  afficher()
  await userEvent.type(saisie(), 'Salut')
  await userEvent.click(screen.getByRole('button', { name: 'Analyser' }))
  await waitFor(() => expect(adresse()).toBe('/conversations/c1'))
  await userEvent.click(screen.getByRole('link', { name: 'Nouvelle analyse' }))

  direct.emettre(['routage', { type_demande: 'analyse', agents: ['web'] }], ['reponse', { contenu: 'Trop tard' }])
  direct.fermer()

  expect(adresse()).toBe('/')
  await new Promise((r) => setTimeout(r, 50))
  expect(screen.queryByText('Trop tard')).toBeNull()
  expect(screen.getByText('Quel incident analysons-nous ?')).toBeTruthy()
  expect(saisie().disabled).toBe(false)
})

it("l'adresse d'une conversation suffit à la rouvrir, comme après un rechargement", async () => {
  detail.messages = [{ role: 'analyste', contenu: 'ancienne demande' }, { role: 'assistant', contenu: 'ancienne réponse' }]

  afficher('/conversations/c1')

  expect(await screen.findByText('ancienne réponse')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Mail bizarre' }).getAttribute('aria-current')).toBe('page')
})

it('une conversation inconnue le dit et propose de revenir à l\'accueil', async () => {
  afficher('/conversations/disparue')

  expect((await screen.findByRole('alert')).textContent).toContain("n'existe plus")
  await userEvent.click(screen.getByRole('link', { name: "Revenir à l'accueil" }))
  expect(adresse()).toBe('/')
  expect(screen.queryByRole('alert')).toBeNull()
})

it("une adresse inconnue ramène à l'accueil", async () => {
  afficher('/ailleurs')
  await waitFor(() => expect(adresse()).toBe('/'))
})

it.each([
  ["l'API est injoignable", () => Promise.reject(new TypeError('réseau'))],
  ['le message est refusé', async () => Response.json({}, { status: 422 })],
])('si %s, le texte saisi est gardé', async (_cas, reponseAuMessage) => {
  const reel = fetch
  vi.stubGlobal('fetch', (url: string, init: RequestInit = {}) =>
    url.endsWith('/messages') ? reponseAuMessage() : reel(url, init))
  afficher()
  await userEvent.type(saisie(), 'un long journal collé')
  await userEvent.click(screen.getByRole('button', { name: 'Analyser' }))

  expect(await screen.findByRole('alert')).toBeTruthy()
  expect(saisie().value).toBe('un long journal collé')
  expect(saisie().disabled).toBe(false)
  expect(adresse()).toBe('/')
})

it('si une réponse à une question est refusée, ce qui a été écrit reste dans le formulaire', async () => {
  Object.assign(detail, { etat: 'questions', questions: QUESTIONS, messages: [{ role: 'analyste', contenu: 'd' }] })
  const reel = fetch
  vi.stubGlobal('fetch', (url: string, init: RequestInit = {}) =>
    url.endsWith('/resume') ? Promise.reject(new TypeError('réseau')) : reel(url, init))
  await ouvrir()
  await userEvent.type(await screen.findByLabelText(/Quel expéditeur/), 'a@b.example')
  await userEvent.click(screen.getByRole('button', { name: 'Envoyer les réponses' }))

  expect(await screen.findByRole('alert')).toBeTruthy()
  expect((screen.getByLabelText(/Quel expéditeur/) as HTMLTextAreaElement).value).toBe('a@b.example')
})

it('tant que des questions attendent, la saisie est désactivée et les réponses partent groupées', async () => {
  Object.assign(detail, { etat: 'questions', questions: QUESTIONS, messages: [{ role: 'analyste', contenu: 'd' }] })
  flux.resume = sse(['fin', { etat: 'terminee', questions: [] }])
  await ouvrir()

  await userEvent.type(await screen.findByLabelText(/Quel expéditeur/), 'a@b.example')
  expect(saisie().disabled).toBe(true)
  await userEvent.click(screen.getByRole('button', { name: 'Envoyer les réponses' }))

  await waitFor(() => expect(envois[0]).toEqual({
    chemin: '/conversations/c1/resume', corps: { reponses: { q1: ['a@b.example', null] } } }))
})

it('continuer sans répondre envoie tout comme non fourni, même après une saisie', async () => {
  Object.assign(detail, { etat: 'questions', questions: QUESTIONS, messages: [{ role: 'analyste', contenu: 'd' }] })
  flux.resume = sse(['fin', { etat: 'terminee', questions: [] }])
  await ouvrir()

  await userEvent.type(await screen.findByLabelText(/Quel lien/), 'x')
  await userEvent.click(screen.getByRole('button', { name: 'Continuer sans répondre' }))

  await waitFor(() => expect(envois[0].corps).toEqual({ reponses: { q1: [null, null] } }))
})

it('après une erreur, la seule action est de relancer', async () => {
  Object.assign(detail, { etat: 'terminee', messages: [{ role: 'analyste', contenu: 'd' }, { role: 'assistant', contenu: 'r' }] })
  flux.messages = sse(['routage', { type_demande: 'analyse', agents: ['web'] }],
    ['erreur', { type: 'quota', message: 'Quota atteint.' }], ['fin', { etat: 'a_relancer', questions: [] }])
  flux.relancer = sse(['fin', { etat: 'terminee', questions: [] }])
  await ouvrir()
  await screen.findByText('r')
  await userEvent.type(saisie(), 'suite')
  Object.assign(detail, { etat: 'a_relancer', messages: [...detail.messages, { role: 'analyste', contenu: 'suite' }] })
  await userEvent.click(screen.getByRole('button', { name: 'Analyser' }))

  expect(await screen.findByText('Quota atteint.')).toBeTruthy()
  expect(screen.getByText('interrompu')).toBeTruthy()
  expect(saisie().disabled).toBe(true)
  await userEvent.click(screen.getByRole('button', { name: "Relancer l'analyse" }))
  await waitFor(() => expect(envois.at(-1)!.chemin).toBe('/conversations/c1/relancer'))
})

it("un clic sur la carte d'un agent montre sa tâche, ses constats et ses hypothèses", async () => {
  Object.assign(detail, {
    messages: [{ role: 'analyste', contenu: 'd' }, { role: 'assistant', contenu: 'Synthèse ok' }],
    analyses: [{ agent: 'reseau', tache: 'Analyser le log SSH', demande: 'd', precisions: [{ question: 'Volume ?', reponse: null }],
      enveloppe: { agent: 'reseau', statut: 'termine', gravite: 'critique', confiance: 0.9, constats: ['500 échecs', 'Hypothèse : IP externe'],
        recommandations: ['Bloquer'], references: ['T1110'], infos_manquantes: [] } }],
  })
  await ouvrir()
  await userEvent.click(await screen.findByRole('button', { name: /Réseau.*critique/ }))

  for (const texte of ['Analyser le log SSH', '500 échecs', 'Hypothèses', 'IP externe', 'T1110', 'information non fournie']) {
    expect(screen.getByText(texte)).toBeTruthy()
  }
  expect(screen.getByText(/Gravité critique, selon l'agent réseau/)).toBeTruthy()
})

it('une API injoignable est dite clairement', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('réseau') }))
  afficher()
  expect((await screen.findByRole('alert')).textContent).toContain("L'API ne répond pas")
})

it('une réponse ne contient ni lien cliquable, ni image chargée, ni HTML', () => {
  const { container } = render(<Reponse texte={'[ici](http://piege.example/x) ![p](http://piege.example/i.png) <img src="http://piege.example/z"> <script>1</script>\n\nhttp://piege.example/nu'} />)
  expect(container.querySelector('a, img, script')).toBeNull()
  expect(container.textContent).toContain('http://piege.example/x') // la preuve reste lisible
})

/** Remplace la réponse de l'API pour les requêtes que `choisir` reconnaît. */
function intercepter(choisir: (chemin: string, methode: string) => Promise<Response> | undefined) {
  const reel = fetch
  vi.stubGlobal('fetch', (url: string, init: RequestInit = {}) =>
    choisir(new URL(url).pathname, init.method ?? 'GET') ?? reel(url, init))
}

it.each([
  ['réussit', () => Response.json({ ...C, id: 'n1', titre: null }, { status: 201 })],
  ['échoue', () => Response.json({}, { status: 500 })],
])('changer de conversation pendant une création qui %s ne touche pas l\'écran ouvert', async (_cas, issue) => {
  let finir!: (r: Response) => void
  intercepter((chemin, methode) =>
    methode === 'POST' && chemin === '/conversations' ? new Promise((r) => void (finir = r)) : undefined)
  detail.messages = [{ role: 'analyste', contenu: 'd' }, { role: 'assistant', contenu: 'autre conversation' }]
  afficher()
  await userEvent.type(saisie(), 'Salut')
  await userEvent.click(screen.getByRole('button', { name: 'Analyser' }))
  await userEvent.click(await screen.findByRole('link', { name: 'Mail bizarre' }))
  await screen.findByText('autre conversation')

  finir(issue())
  await new Promise((r) => setTimeout(r, 50))

  expect(adresse()).toBe('/conversations/c1')
  expect(saisie().disabled).toBe(false)
  expect(screen.queryByRole('alert')).toBeNull()
})

it('si la relecture après un traitement échoue, la saisie reste bloquée et la réponse finit par s\'afficher', async () => {
  flux.messages = sse(['routage', { type_demande: 'salutation', agents: [] }], ['fin', { etat: 'terminee', questions: [] }])
  let pannes = 1
  intercepter((chemin, methode) => {
    if (methode === 'GET' && chemin === '/conversations/c1' && pannes-- > 0) return Promise.reject(new TypeError('réseau'))
  })
  afficher()
  await userEvent.type(saisie(), 'Salut')
  detail.messages = [{ role: 'analyste', contenu: 'Salut' }, { role: 'assistant', contenu: 'Réponse retrouvée' }]
  await userEvent.click(screen.getByRole('button', { name: 'Analyser' }))

  expect(await screen.findByRole('alert')).toBeTruthy()
  expect(saisie().disabled).toBe(true)
  expect(await screen.findByText('Réponse retrouvée', {}, { timeout: 6000 })).toBeTruthy()
  expect(screen.queryByRole('alert')).toBeNull()
  expect(saisie().disabled).toBe(false)
}, 10000)

it('deux premiers envois refusés ne laissent pas deux conversations vides', async () => {
  let creations = 0
  intercepter((chemin, methode) => {
    if (methode === 'POST' && chemin === '/conversations') creations++
    if (chemin.endsWith('/messages')) return Promise.resolve(Response.json({}, { status: 422 }))
  })
  afficher()
  await userEvent.type(saisie(), 'Salut')
  for (let essai = 0; essai < 2; essai++) {
    await userEvent.click(screen.getByRole('button', { name: 'Analyser' }))
    await screen.findByRole('alert')
  }

  expect(creations).toBe(1)
})

it('après un chargement raté, un nouveau clic sur la conversation réessaie', async () => {
  let pannes = 1
  intercepter((chemin) => {
    if (chemin === '/conversations/c1' && pannes-- > 0) return Promise.reject(new TypeError('réseau'))
  })
  detail.messages = [{ role: 'analyste', contenu: 'd' }, { role: 'assistant', contenu: 'enfin chargée' }]
  await ouvrir()
  await screen.findByRole('alert')

  await userEvent.click(screen.getByRole('link', { name: 'Mail bizarre' }))

  expect(await screen.findByText('enfin chargée')).toBeTruthy()
  expect(screen.queryByRole('alert')).toBeNull()
})

it.each([
  ['avec un outil', [{ outil: 'classifier_ip', statut: 'ok', donnees: {
    adresses: [{ adresse: '10.0.4.23', categorie: 'privée' }], adresses_non_listees: 0 } }], 1],
  ['sans la clé, comme une ancienne conversation', undefined, 0],
])("le détail d'une analyse %s montre les vérifications faites par le code", async (_cas, outils, sections) => {
  Object.assign(detail, {
    messages: [{ role: 'analyste', contenu: 'd' }, { role: 'assistant', contenu: 'Synthèse ok' }],
    analyses: [{ agent: 'reseau', tache: 'Analyser le log', demande: 'd', precisions: [], outils,
      enveloppe: { agent: 'reseau', statut: 'termine', gravite: 'faible', confiance: 0.5, constats: ['c'],
        recommandations: [], references: [], infos_manquantes: [] } }],
  })
  await ouvrir()
  await userEvent.click(await screen.findByRole('button', { name: /Réseau/ }))

  expect(screen.queryAllByText(/Vérifications des outils/)).toHaveLength(sections)
  expect(screen.queryAllByText('10.0.4.23 : privée')).toHaveLength(sections)
})

it('sous une réponse analysée, « Rapport PDF » ouvre le rapport dans un nouvel onglet', async () => {
  Object.assign(detail, { analyses: [{ agent: 'reseau', tache: 't', demande: 'd', precisions: [],
    enveloppe: { agent: 'reseau', statut: 'termine', gravite: 'faible', confiance: 0.5, constats: [], recommandations: [],
      references: [], infos_manquantes: [] } }],
    messages: [{ role: 'analyste', contenu: 'd' }, { role: 'assistant', contenu: 'r' },
      { role: 'analyste', contenu: 'bonjour' }, { role: 'assistant', contenu: 'salut' }] })
  await ouvrir()
  await screen.findByText('salut')

  const [lien, ...autres] = screen.getAllByRole('link', { name: 'Rapport PDF' })
  expect(autres).toHaveLength(0)
  expect([lien.getAttribute('href'), lien.getAttribute('target'), lien.getAttribute('rel')])
    .toEqual(['/conversations/c1/rapport/1', '_blank', 'noopener'])
})
