import { expect, it } from 'vitest'
import { grouperParJour } from './historique'

it('groupe les conversations par jour', () => {
  const c = (id: string, creee_le: string) => ({ id, titre: id, creee_le })
  const groupes = grouperParJour([c('a', '2026-11-29T10:00:00'), c('b', '2026-11-28T10:00:00'), c('d', '2026-11-20T10:00:00')],
    new Date('2026-11-29T12:00:00'))
  expect(groupes.map(([nom, liste]) => [nom, liste.map((x) => x.id)])).toEqual([
    ["Aujourd'hui", ['a']], ['Hier', ['b']], ['Plus tôt', ['d']],
  ])
})
