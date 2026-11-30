import { expect, it } from 'vitest'
import { nomAgent, separerHypotheses } from './agents'

it('nomme les agents, et garde tel quel un agent ajouté au registre', () => {
  expect([nomAgent('reseau'), nomAgent('synthese'), nomAgent('cloud')]).toEqual(['Réseau', 'Synthèse', 'cloud'])
})

it('range à part les constats annoncés comme hypothèses, sans répéter le mot', () => {
  expect(separerHypotheses(['500 échecs', 'Hypothèse : IP externe', ' hypothese que le service est exposé'])).toEqual({
    observes: ['500 échecs'],
    hypotheses: ['IP externe', ' hypothese que le service est exposé'],
  })
})
