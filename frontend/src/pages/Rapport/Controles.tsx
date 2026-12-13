/** Les réglages du rapport, à l'écran seulement. */
export default function Controles({ avecMessage, changer }: { avecMessage: boolean; changer: (valeur: boolean) => void }) {
  return (
    <div className="controles sans-impression">
      <label>
        <input type="checkbox" checked={avecMessage} onChange={(e) => changer(e.target.checked)} />
        Inclure le message d'origine
      </label>
      <button className="prim" onClick={() => window.print()}>Enregistrer en PDF</button>
      <p>
        {avecMessage
          ? 'Tout ce que vous avez saisi est repris, secrets compris.'
          : 'Les secrets reconnus sont cachés. La réponse et les constats peuvent quand même citer vos données.'}
        {' '}Relisez avant de partager. Dans la fenêtre d'impression, choisissez « Enregistrer au format PDF ».
      </p>
    </div>
  )
}
