import type { Conversation } from './types'

export function grouperParJour(liste: Conversation[], maintenant = new Date()): [string, Conversation[]][] {
  const hier = new Date(maintenant)
  hier.setDate(hier.getDate() - 1)
  const groupes = new Map<string, Conversation[]>([["Aujourd'hui", []], ['Hier', []], ['Plus tôt', []]])
  for (const c of liste) {
    const jour = new Date(c.creee_le).toDateString()
    const nom = jour === maintenant.toDateString() ? "Aujourd'hui" : jour === hier.toDateString() ? 'Hier' : 'Plus tôt'
    groupes.get(nom)!.push(c)
  }
  return [...groupes].filter(([, l]) => l.length)
}
