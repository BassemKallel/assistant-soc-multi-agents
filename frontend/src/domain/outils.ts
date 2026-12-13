// Comment les vérifications faites par les outils se présentent à l'analyste.

import type { ResultatOutil } from './types'

const NOMS: Record<string, string> = { classifier_ip: 'Type des adresses IP' }

export function lignesOutil({ outil, statut, donnees }: ResultatOutil): string[] {
  const nom = NOMS[outil] ?? outil
  if (statut === 'rien_trouve') return [`${nom} : rien trouvé`]
  if (statut === 'format_non_reconnu') return [`${nom} : l'outil n'a pas pu conclure`]
  const lignes = (donnees.adresses ?? []).map((a) => `${a.adresse} : ${a.categorie}`)
  if (donnees.adresses_non_listees) lignes.push(`Adresses non listées : ${donnees.adresses_non_listees}`)
  return lignes
}
