import { describe, expect, it } from 'vitest'
import { ecranDe } from './ecran'
import { analyse, detail } from './fabriques'
import { demarrer, suivre } from './progression'

const QUESTIONS = [{ id: 'q', agent: 'phishing', questions: ['Quel lien ?'] }]
const cartes = (e: ReturnType<typeof ecranDe>) => e.echanges.at(-1)!.cartes.map((c) => [c.agent, c.etape])

describe('ecranDe', () => {
  it('conversation terminée : saisie ouverte, rien à répondre ni à relancer', () => {
    const e = ecranDe(detail({ messages: [{ role: 'analyste', contenu: 'd1' }, { role: 'assistant', contenu: 'r' }],
      analyses: [analyse('web', 'd1')] }), null, false)
    expect(e).toMatchObject({ questions: [], interruption: null, attente: false,
      saisie: { bloquee: false, note: 'Ctrl + Entrée pour envoyer.' } })
    expect(e.echanges[0].reponse).toBe('r')
    expect(cartes(e)).toEqual([['web', 'fini'], ['synthese', 'fini']])
  })

  it('des questions attendent : la saisie est bloquée et elles sont à poser', () => {
    const e = ecranDe(detail({ etat: 'questions', questions: QUESTIONS }), null, false)
    expect(e.questions).toEqual(QUESTIONS)
    expect(e.saisie).toEqual({ bloquee: true, note: 'Répondez aux questions ci-dessus, ou continuez sans répondre.' })
    expect(cartes(e)[0]).toEqual(['phishing', 'question'])
  })

  it('pendant un traitement : ni formulaire ni relance, et la réponse en direct s\'affiche', () => {
    const d = detail({ etat: 'questions', questions: QUESTIONS })
    const e = ecranDe(d, suivre(demarrer(d), { nom: 'reponse', donnees: { contenu: 'en direct' } }), true)
    expect(e).toMatchObject({ questions: [], interruption: null, saisie: { bloquee: true } })
    expect(e.echanges[0].reponse).toBe('en direct')
  })

  it('avant le routage, une ligne d\'attente remplace les cartes', () => {
    const d = detail()
    expect(ecranDe(d, demarrer(d), true)).toMatchObject({ attente: true })
  })

  it('à relancer : le message de l\'erreur, ou à défaut une explication', () => {
    const d = detail({ etat: 'a_relancer' })
    const vif = { ...demarrer(d), erreur: { type: 'quota', message: 'Quota atteint.' } }
    expect(ecranDe(d, vif, false).interruption).toBe('Quota atteint.')
    expect(ecranDe(d, null, false).interruption).toContain('Relancez')
    expect(ecranDe(d, null, false).saisie.bloquee).toBe(true)
  })

  it('rouverte pendant son traitement : rien n\'est dit interrompu', () => {
    const e = ecranDe(detail({ etat: 'en_cours', analyses: [analyse('web', 'd1')] }), null, false)
    expect(cartes(e)).toEqual([['web', 'fini']]) // on ignore s'il reste d'autres agents : pas de carte synthèse
    expect(e).toMatchObject({ attente: true, interruption: null, saisie: { bloquee: true } })
  })

  it('seul le dernier échange reçoit la progression et les questions', () => {
    const d = detail({ etat: 'questions', questions: QUESTIONS, analyses: [analyse('web', 'd1')],
      messages: [{ role: 'analyste', contenu: 'd1' }, { role: 'assistant', contenu: 'r1' }, { role: 'analyste', contenu: 'd2' }] })
    const [premier, second] = ecranDe(d, null, false).echanges
    expect(premier.cartes.map((c) => c.agent)).toEqual(['web', 'synthese'])
    expect(second.cartes.map((c) => c.agent)).toEqual(['phishing', 'synthese'])
  })
})

it('une relance garde les agents déjà annoncés', () => {
  const d = detail({ etat: 'a_relancer' })
  const ancien = suivre(demarrer(detail()), { nom: 'routage', donnees: { agents: ['web', 'reseau'] } })
  expect(demarrer(d, ancien).agents).toEqual(['web', 'reseau'])
  expect(demarrer(detail(), ancien).agents).toEqual([]) // hors relance, rien n'est repris
})

it('un flux coupé qui laisse la demande à relancer ne montre plus rien « en cours »', () => {
  const d = detail({ etat: 'a_relancer' })
  const vif = suivre(demarrer(detail()), { nom: 'routage', donnees: { agents: ['web'] } })
  const cartesAffichees = ecranDe(d, vif, false).echanges[0].cartes
  expect(cartesAffichees.map((c) => c.etape)).not.toContain('cours')
  expect(cartesAffichees[0]).toMatchObject({ agent: 'web', etape: 'interrompu' })
})

it('relancée après un rechargement : rien n\'est dit de la synthèse tant que les agents sont inconnus', () => {
  const d = detail({ etat: 'a_relancer', analyses: [analyse('web', 'd1')] })
  const direct = demarrer(d)
  expect(cartes(ecranDe(d, direct, true))).toEqual([['web', 'fini']])
  // L'agent relancé conclut en direct : il a sa carte, même si le routage ne l'avait pas annoncé.
  const suite = suivre(direct, { nom: 'agent', donnees: { agent: 'reseau', statut: 'termine', gravite: 'faible', confiance: 1 } })
  expect(cartes(ecranDe(d, suite, true))).toEqual([['web', 'fini'], ['reseau', 'fini']])
})

it("un rapport n'existe que pour une réponse enregistrée qui a des analyses", () => {
  const d = detail({ analyses: [analyse('web', 'd1')], messages: [{ role: 'analyste', contenu: 'd1' },
    { role: 'assistant', contenu: 'r1' }, { role: 'analyste', contenu: 'bonjour' }, { role: 'assistant', contenu: 'r2' }] })
  expect(ecranDe(d, null, false).echanges.map((e) => e.rapport)).toEqual([true, false])
  // Réponse encore en direct : elle s'affiche, mais le rapport attend qu'elle soit enregistrée.
  const enDirect = detail({ analyses: [analyse('web', 'd1')] })
  const vif = suivre(demarrer(enDirect), { nom: 'reponse', donnees: { contenu: 'en direct' } })
  expect(ecranDe(enDirect, vif, true).echanges[0]).toMatchObject({ reponse: 'en direct', rapport: false })
})
