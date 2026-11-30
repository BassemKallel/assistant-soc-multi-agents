import { describe, expect, it } from 'vitest'
import { echangesDe } from './echanges'
import { analyse, detail } from './fabriques'

describe('echangesDe', () => {
  it('rattache à chaque message ses analyses et sa réponse', () => {
    const d = detail({
      messages: [{ role: 'analyste', contenu: 'd1' }, { role: 'assistant', contenu: 'r1' }, { role: 'analyste', contenu: 'd2' }],
      analyses: [analyse('web', 'd1'), analyse('reseau', 'd2')],
    })
    expect(echangesDe(d).map((t) => [t.demande, t.reponse, t.analyses.map((a) => a.agent)])).toEqual([
      ['d1', 'r1', ['web']], ['d2', null, ['reseau']],
    ])
  })

  it('deux messages identiques ne se partagent pas leurs analyses', () => {
    const d = detail({
      messages: [{ role: 'analyste', contenu: 'd' }, { role: 'assistant', contenu: 'r1' },
        { role: 'analyste', contenu: 'd' }, { role: 'assistant', contenu: 'r2' }],
      analyses: [analyse('web', 'd'), analyse('web', 'd')],
    })
    expect(echangesDe(d).map((t) => t.analyses.length)).toEqual([1, 1])
  })

  it('un échange dont un agent attend encore garde les suivantes en ordre', () => {
    const d = detail({
      messages: [{ role: 'analyste', contenu: 'd' }, { role: 'assistant', contenu: 'r' }, { role: 'analyste', contenu: 'd' }],
      analyses: [analyse('web', 'd'), analyse('phishing', 'd'), analyse('web', 'd')],
    })
    expect(echangesDe(d).map((t) => t.analyses.map((a) => a.agent))).toEqual([['web', 'phishing'], ['web']])
  })
})
