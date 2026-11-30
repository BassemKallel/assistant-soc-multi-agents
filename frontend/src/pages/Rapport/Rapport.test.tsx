import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import Routage from '../../app/Routage'
import { analyse, detail } from '../../domain/fabriques'
import type { Detail } from '../../domain/types'

const SECRET = 'Abc123!'
let conversation: Detail

// Le pire cas : le modèle a recopié le mot de passe partout, et le message en porte un aussi.
const piegee = (): Detail => detail({
  id: 'c1', titre: 'Titre tiré du message du comptable', secrets: [SECRET, 'cle_ab_cd'],
  messages: [
    { role: 'analyste', contenu: `Message d'origine avec password=${SECRET} vu sur http://piege.example/x` },
    { role: 'assistant', contenu: `Conclusion : le mot de passe ${SECRET} et cle_ab_cd ont servi. [portail](http://piege.example/x)` },
  ],
  analyses: [{
    ...analyse('reseau', `Message d'origine avec password=${SECRET} vu sur http://piege.example/x`, {
      gravite: 'critique', constats: [`Connexion avec ${SECRET}`, 'Hypothèse : écrire à chef@entreprise.example'],
      recommandations: [`Changer ${SECRET} puis voir www.piege.example`], references: ['T1078'] }),
    tache: 'Tâche recopiée du message',
    precisions: [{ question: 'Quel lien ?', reponse: 'Réponse saisie par l\'analyste' }],
    outils: [{ outil: 'classifier_ip', statut: 'ok', donnees: {
      adresses: [{ adresse: '10.0.4.23', categorie: 'privée' }], adresses_non_listees: 0 } }],
  }],
})

beforeEach(() => {
  conversation = piegee()
  document.title = 'Assistant SOC'
  vi.stubGlobal('fetch', vi.fn(async () => Response.json(conversation)))
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const ouvrir = (numero: string | number = 1) =>
  render(<MemoryRouter initialEntries={[`/conversations/c1/rapport/${numero}`]}><Routage /></MemoryRouter>)
const NON_DESARME = /(https?|ftp):\/\/|www\.[\p{L}]|[\p{L}\p{N}]@[\p{L}\p{N}-]+\.[\p{L}]/u

it('case décochée : rien de ce qui a été saisi, aucun secret reconnu, aucune adresse armée', async () => {
  const { container } = ouvrir()
  await screen.findByRole('heading', { name: /Rapport d'analyse/ })
  const texte = container.textContent!

  for (const absent of [SECRET, 'cle_ab_cd', "Message d'origine avec", 'Titre tiré du message', 'Tâche recopiée', 'Quel lien ?',
    'Réponse saisie']) {
    expect(texte).not.toContain(absent)
  }
  expect(texte).not.toMatch(NON_DESARME)
  expect(container.querySelector('a, img')).toBeNull()
  expect(document.title).toMatch(/^rapport-soc-\d{4}-\d{2}-\d{2}$/)
  for (const present of ['Assistant SOC', 'Confidentiel', 'Gravité critique', '[secret masqué]', 'Agent Réseau', '10.0.4.23 : privée',
    'hxxp://piege[.]example/x', 'chef[@]entreprise[.]example', 'www[.]piege[.]example', 'T1078', "À vérifier par l'analyste"]) {
    expect(texte).toContain(present)
  }
  expect((screen.getByRole('checkbox', { name: "Inclure le message d'origine" }) as HTMLInputElement).checked).toBe(false)
})

it('case cochée : le message, la tâche et les précisions reviennent, secrets compris, toujours désarmés', async () => {
  const { container } = ouvrir()
  await userEvent.click(await screen.findByRole('checkbox', { name: "Inclure le message d'origine" }))
  const texte = container.textContent!

  for (const present of ["Message d'origine avec password=Abc123!", 'Tâche recopiée', 'Quel lien ?', 'Réponse saisie', 'cle_ab_cd']) {
    expect(texte).toContain(present)
  }
  expect(texte).not.toContain('[secret masqué]')
  expect(texte).not.toMatch(NON_DESARME)
  expect(texte).not.toContain('Titre tiré du message')
})

it('une ligne qui commence par un secret reste visible', async () => {
  conversation.messages[1] = { role: 'assistant', contenu: `Avant.\n\n${SECRET}: compte compromis` }
  const { container } = ouvrir()
  await screen.findByRole('heading', { name: /Rapport d'analyse/ })

  expect(container.textContent).toContain('[secret masqué]: compte compromis')
})

it('sans la liste des secrets (API non redémarrée), aucun rapport n\'est affiché', async () => {
  delete (conversation as Partial<Detail>).secrets
  const { container } = ouvrir()

  expect((await screen.findByRole('alert')).textContent).toContain('Redémarrez')
  expect(container.textContent).not.toContain(SECRET)
})

it('la gravité est placée sous le titre du rapport, avant la synthèse', async () => {
  ouvrir()
  const gravite = await screen.findByText(/Gravité critique/)
  const synthese = screen.getByRole('heading', { name: 'Synthèse' })

  expect(gravite.compareDocumentPosition(synthese) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(screen.getAllByText(/Gravité critique, selon/)).toHaveLength(1)
})

it('le bouton ouvre la fenêtre d\'impression, et ni lui ni la case ne s\'impriment', async () => {
  const imprimer = vi.fn()
  vi.stubGlobal('print', imprimer)
  ouvrir()
  const bouton = await screen.findByRole('button', { name: 'Enregistrer en PDF' })
  await userEvent.click(bouton)

  expect(imprimer).toHaveBeenCalledTimes(1)
  expect(bouton.closest('.sans-impression')).toBeTruthy()
  expect(screen.getByRole('checkbox').closest('.sans-impression')).toBeTruthy()
})

it.each(['2', '0', 'abc', '1.5'])('le numéro « %s » ne désigne aucune demande à rapporter', async (numero) => {
  ouvrir(numero)
  expect((await screen.findByRole('alert')).textContent).toContain('Aucun rapport')
})

it('deux demandes identiques : le rapport prévient que les analyses peuvent être mélangées', async () => {
  const [demande, reponse] = conversation.messages
  conversation.messages = [demande, reponse, demande, reponse]
  ouvrir()
  expect((await screen.findByRole('alert')).textContent).toContain('plusieurs demandes identiques')
})

it('une conversation introuvable le dit', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => Response.json({}, { status: 404 })))
  ouvrir()
  expect((await screen.findByRole('alert')).textContent).toContain("n'existe plus")
})
