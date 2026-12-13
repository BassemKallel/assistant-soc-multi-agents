export default function Interruption({ message, relancer, bloquee }: {
  message: string; relancer: () => void; bloquee: boolean
}) {
  return (
    <div className="err" role="alert">
      <h2>Analyse interrompue</h2>
      <p>{message}</p>
      <button className="prim" disabled={bloquee} onClick={relancer}>Relancer l'analyse</button>
    </div>
  )
}
