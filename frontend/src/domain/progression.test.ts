import { describe, expect, it } from 'vitest'
import { analyse, detail } from './fabriques'
import { cartesDe, demarrer, suivre } from './progression'

describe('progression', () => {
  it('suit le routage, les agents et la réponse', () => {
    let vif = demarrer(detail())
    expect(vif.agents).toEqual([])
    vif = suivre(vif, { nom: 'routage', donnees: { type_demande: 'analyse', agents: ['phishing', 'reseau'] } })
    vif = suivre(vif, { nom: 'agent', donnees: { agent: 'reseau', statut: 'termine', gravite: 'critique', confiance: 0.9 } })
    expect(cartesDe([], vif, [], false).map((c) => [c.agent, c.etape])).toEqual([
      ['phishing', 'cours'], ['reseau', 'fini'], ['synthese', 'attend'],
    ])
    vif = suivre(vif, { nom: 'reponse', donnees: { contenu: 'ok' } })
    expect(vif.reponse).toBe('ok')
  })

  it("une salutation n'affiche aucune carte", () => {
    const vif = suivre(demarrer(detail()), { nom: 'routage', donnees: { type_demande: 'salutation', agents: [] } })
    expect(cartesDe([], vif, [], false)).toEqual([])
  })

  it("à une reprise, retrouve les agents par les questions et les analyses déjà conclues", () => {
    const d = detail({ etat: 'questions', analyses: [analyse('reseau', 'd1')],
      questions: [{ id: 'q', agent: 'phishing', questions: ['?'] }] })
    const vif = demarrer(d)
    expect(vif.agents.sort()).toEqual(['phishing', 'reseau'])
    expect(cartesDe(d.analyses, vif, [], false).find((c) => c.agent === 'reseau')?.etape).toBe('fini')
  })

  it('un agent qui attend une réponse, ou interrompu par une erreur, le dit', () => {
    const q = [{ id: 'q', agent: 'phishing', questions: ['?'] }]
    expect(cartesDe([analyse('reseau', 'd1')], null, q, false).map((c) => c.etape)).toEqual(['question', 'fini', 'attend'])
    const vif = { ...demarrer(detail()), agents: ['web'], erreur: { type: 'quota', message: 'm' } }
    expect(cartesDe([], vif, [], false)[0].etape).toBe('interrompu')
  })

  it("une analyse à qui il manque une information est incomplète", () => {
    const cartes = cartesDe([analyse('web', 'd1', { infos_manquantes: ['x'] })], null, [], true)
    expect(cartes[0].texte).toContain('incomplète')
    expect(cartes[1]).toMatchObject({ agent: 'synthese', etape: 'fini' })
  })
})
