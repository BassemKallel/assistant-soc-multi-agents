import { expect, it } from 'vitest'
import { analyse } from './fabriques'
import { graviteMax } from './gravite'

it('la gravité la plus élevée garde son agent', () => {
  expect(graviteMax([analyse('web', 'd', { gravite: 'faible' }), analyse('reseau', 'd', { gravite: 'critique' })]))
    .toEqual({ gravite: 'critique', agent: 'reseau', confiance: 0.9 })
  expect(graviteMax([analyse('web', 'd', { gravite: null })])).toBeNull()
})
