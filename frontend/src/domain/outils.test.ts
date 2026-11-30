import { expect, it } from 'vitest'
import { lignesOutil } from './outils'

it('classifier_ip : une ligne par adresse, puis le nombre d\'adresses écartées', () => {
  const donnees = { adresses: [{ adresse: '10.0.4.23', categorie: 'privée' }, { adresse: '8.8.8.8', categorie: 'publique' }],
    adresses_non_listees: 3 }
  expect(lignesOutil({ outil: 'classifier_ip', statut: 'ok', donnees })).toEqual(
    ['10.0.4.23 : privée', '8.8.8.8 : publique', 'Adresses non listées : 3'])
  expect(lignesOutil({ outil: 'classifier_ip', statut: 'ok', donnees: { ...donnees, adresses_non_listees: 0 } })).toHaveLength(2)
})

it.each([
  ['rien_trouve', 'Type des adresses IP : rien trouvé'],
  ['format_non_reconnu', "Type des adresses IP : l'outil n'a pas pu conclure"],
] as const)('un outil au statut %s le dit en clair', (statut, ligne) => {
  expect(lignesOutil({ outil: 'classifier_ip', statut, donnees: {} })).toEqual([ligne])
})
