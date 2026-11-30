// Parler à l'API : adresse, requêtes et ce qu'on dit à l'analyste quand elles échouent.
import config from '../config.json'

export class ErreurApi extends Error {
  constructor(public code: number | null) {
    super(
      code === null ? "L'API ne répond pas. Vérifiez que le serveur est lancé, puis réessayez."
      : code === 409 ? 'Une autre action est déjà en cours pour cette conversation.'
      : code === 404 ? "Cette conversation n'existe plus."
      : code === 422 ? 'Le message a été refusé : il est vide ou contient un caractère illisible.'
      : `L'API a répondu par une erreur (${code}).`,
    )
  }
}

/** Une erreur qui n'est pas un refus de l'API vient d'une lecture interrompue. */
export const messageDe = (erreur: unknown) =>
  erreur instanceof ErreurApi ? erreur.message : "La connexion avec l'API a été coupée."

export async function appeler(chemin: string, corps?: unknown, methode = 'GET'): Promise<Response> {
  let reponse: Response
  try {
    reponse = await fetch(config.apiUrl + chemin, {
      method: methode,
      ...(corps === undefined ? {} : { headers: { 'content-type': 'application/json' }, body: JSON.stringify(corps) }),
    })
  } catch {
    throw new ErreurApi(null)
  }
  if (!reponse.ok) throw new ErreurApi(reponse.status)
  return reponse
}
