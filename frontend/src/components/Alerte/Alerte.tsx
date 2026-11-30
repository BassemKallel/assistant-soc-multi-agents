/** Un problème de communication avec l'API, en tête de page. */
export default function Alerte({ message }: { message: string | null }) {
  return message ? <p className="colonne err" role="alert">{message}</p> : null
}
