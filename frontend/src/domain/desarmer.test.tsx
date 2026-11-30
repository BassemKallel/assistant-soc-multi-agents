import { cleanup, render } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import Reponse from '../components/Reponse/Reponse'
import { desarmer, greffonDesarmement } from './desarmer'

afterEach(cleanup)

describe('desarmer', () => {
  it.each([
    ['http://piege.example/a.php?x=1', 'hxxp://piege[.]example/a.php?x=1'],
    ['HTTPS://portail.rh.example:8443/connexion', 'hxxps://portail[.]rh[.]example:8443/connexion'],
    ['ftp://depot.example/f.zip', 'fxp://depot[.]example/f.zip'],
    // L'adresse IP reste telle quelle, pour pouvoir la bloquer.
    ['http://203.0.113.5/x', 'hxxp://203.0.113.5/x'],
    ['http://banque.example@piege.example/a', 'hxxp://banque[.]example[@]piege[.]example/a'],
    ['http://a.example/?u=http://b.example', 'hxxp://a[.]example/?u=hxxp://b[.]example'],
    ['voir www.piege.example/x', 'voir www[.]piege[.]example/x'],
    ['écrire à jean.dupont@entreprise.example.', 'écrire à jean.dupont[@]entreprise[.]example.'],
    ['root@10.0.0.1', 'root[@]10.0.0.1'],
    ['(voir http://piege.example).', '(voir hxxp://piege[.]example).'],
    ['_http://piege.example/x_', '_hxxp://piege[.]example/x_'],
    ['__www.piege.example__', '__www[.]piege[.]example__'],
    ['xhttp://piege.example', 'xhxxp://piege[.]example'],
    // Mal écrites, mais le schéma est désarmé quand même.
    ['http://"piege.example"/', 'hxxp://"piege.example"/'],
    ['http://<piege.example>', 'hxxp://<piege.example>'],
    ['http:// piege.example', 'hxxp:// piege.example'],
    ['sftp://depot.example et ftps://autre.example', 'sfxp://depot[.]example et fxps://autre[.]example'],
    ['bob@bücher.example', 'bob[@]bücher[.]example'], // accent écrit à part (forme décomposée)
  ])('%s', (avant, apres) => {
    expect(desarmer(avant)).toBe(apres)
    expect(desarmer(apres)).toBe(apres) // un texte déjà désarmé ne change plus
  })

  it('reste rapide sur un long bloc sans espace, comme du base64', () => {
    const debut = performance.now()
    desarmer('QUJD'.repeat(50_000))
    expect(performance.now() - debut).toBeLessThan(500)
  })

  it.each(['10.0.4.23', 'Facture_impayee.zip', 'T1566.002', 'version 2.4.1', 'GET /a.php HTTP/1.1', 'etc. Puis la suite.'])(
    'laisse « %s » intact', (texte) => expect(desarmer(texte)).toBe(texte))
})

describe('greffonDesarmement', () => {
  const rendre = (markdown: string) => render(<Reponse texte={markdown} greffons={[greffonDesarmement]} />).container

  it.each([
    ['un lien', '[portail](http://piege.example/x)', 'portail (hxxp://piege[.]example/x)'],
    ['un lien par référence', '[portail][1]\n\n[1]: http://piege.example/x', 'portail (hxxp://piege[.]example/x)'],
    ['un lien automatique', '<http://piege.example/x>', 'hxxp://piege[.]example/x'],
    ['un e-mail automatique', '<nom@piege.example>', 'nom[@]piege[.]example'],
    ['une image', '![pixel](http://piege.example/p.png)', '[image non chargée : pixel] (hxxp://piege[.]example/p.png)'],
    ['un code en ligne', '`http://piege.example/x`', 'hxxp://piege[.]example/x'],
    ['un bloc de code', '```\nGET http://piege.example/x\n```', 'GET hxxp://piege[.]example/x'],
    ['des entités HTML', '&#104;ttp://piege&#46;example/x', 'hxxp://piege[.]example/x'],
    ['du HTML brut', '<img src="http://piege.example/z">', 'hxxp://piege[.]example/z'],
    ['une définition jamais citée', '[IOC]: http://piege.example/x', 'IOC : hxxp://piege[.]example/x'],
    // La mise en forme coupe l'adresse en morceaux, que l'écran recolle.
    ['du gras sur le domaine', 'http://**piege.example**/x', 'hxxp://piege[.]example/x'],
    ['du gras sur le schéma', 'ht**tp://piege.example/x**', 'hxxp://piege[.]example/x'],
    ['un code sur « www »', '`www`.piege.example', 'www[.]piege[.]example'],
    ['du gras dans un e-mail', 'nom@**piege**.example', 'nom[@]piege[.]example'],
    ['un lien qui complète « www »', '[ww](ww)w.piege.example', 'www[.]piege[.]example'],
    ['du soulignement dans le domaine', '- voir http://__piege__.example', 'hxxp://piege[.]example'],
  ])('%s reste visible et désarmé, sans lien ni image', (_cas, markdown, attendu) => {
    const page = rendre(markdown)

    expect(page.textContent).toContain(attendu)
    expect(page.textContent).not.toMatch(/https?:\/\/|piege\.example/i)
    expect(page.querySelector('a, img, [href], [src]')).toBeNull()
  })
})
