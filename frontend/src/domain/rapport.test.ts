import { describe, expect, it } from 'vitest'
import { analyse } from './fabriques'
import { analysePourRapport, cacherSecrets, redacteur } from './rapport'

describe('cacherSecrets', () => {
  it('remplace chaque occurrence entière, la plus longue valeur d\'abord, sans retoucher le remplacement', () => {
    const texte = 'mdp Abc123!, puis (Abc123!) et ab_cd_ef ; aussi secret et Abc123!-bis'
    expect(cacherSecrets(texte, ['secret', 'ab_cd', 'ab_cd_ef', 'Abc123!'])).toBe(
      'mdp [secret masqué], puis ([secret masqué]) et [secret masqué] ; aussi [secret masqué] et [secret masqué]-bis')
  })

  it.each(['_Hunter2xyz_', '__Hunter2xyz__', 'Hunter2xyzbis', 'avantHunter2xyz'])(
    'un secret collé à autre chose est caché quand même : %s', (texte) => {
      expect(cacherSecrets(texte, ['Hunter2xyz'])).not.toContain('Hunter2xyz')
    })

  it('une clé reconnue au milieu d\'un mot est cachée', () => {
    expect(cacherSecrets('idAKIAABCDEFGHIJKLMNOP', ['AKIAABCDEFGHIJKLMNOP'])).toBe('id[secret masqué]')
  })

  it('un secret qui est un mot courant est caché même souligné', () => {
    expect(cacherSecrets('_publique_ et publique2', ['publique'])).toBe('_[secret masqué]_ et [secret masqué]2')
  })

  it('ne touche pas un mot qui contient le secret, accents compris', () => {
    expect(cacherSecrets('publiquement, impublique, publiqué', ['publique'])).toBe('publiquement, impublique, publiqué')
  })

  it('sans secret, le texte est inchangé', () => {
    expect(cacherSecrets('rien', [])).toBe('rien')
    expect(cacherSecrets('rien', [''])).toBe('rien') // une valeur vide ne désigne rien
  })
})

describe('analysePourRapport', () => {
  const piege = {
    ...analyse('reseau', 'd1', { constats: ['mdp Abc123! sur http://piege.example'], recommandations: ['Changer publique'],
      infos_manquantes: ['qui connaît Abc123! ?'] }),
    tache: 'Tâche avec Abc123!',
    precisions: [{ question: 'Où ?', reponse: 'a@b.example' }],
    outils: [{ outil: 'classifier_ip', statut: 'ok' as const,
      donnees: { adresses: [{ adresse: '8.8.8.8', categorie: 'publique' }], adresses_non_listees: 0 } }],
  }

  it('cache les secrets et désarme les textes, sans jamais réécrire une catégorie d\'outil', () => {
    const a = analysePourRapport(piege, redacteur(['Abc123!', 'publique']))

    expect(a.enveloppe.constats).toEqual(['mdp [secret masqué] sur hxxp://piege[.]example'])
    expect(a.enveloppe.recommandations).toEqual(['Changer [secret masqué]'])
    expect(a.enveloppe.infos_manquantes).toEqual(['qui connaît [secret masqué] ?'])
    expect(a.outils![0].donnees.adresses).toEqual([{ adresse: '8.8.8.8', categorie: 'publique' }])
    expect(piege.enveloppe.constats[0]).toContain('Abc123!') // l'original n'est pas modifié
  })

  it('sans secret à cacher, il ne fait que désarmer, message compris', () => {
    const a = analysePourRapport(piege, redacteur([]))

    expect(a.tache).toBe('Tâche avec Abc123!')
    expect(a.precisions).toEqual([{ question: 'Où ?', reponse: 'a[@]b[.]example' }])
  })
})
