// Données de test partagées par les tests du domaine.
import type { Analyse, Detail } from './types'

export const analyse = (agent: string, demande: string, plus: Partial<Analyse['enveloppe']> = {}): Analyse => ({
  agent, tache: 't', demande, precisions: [],
  enveloppe: { agent, statut: 'termine', gravite: 'moyenne', confiance: 0.9, constats: [], recommandations: [],
    references: [], infos_manquantes: [], ...plus },
})

export const detail = (plus: Partial<Detail> = {}): Detail => ({
  id: 'c', titre: 't', creee_le: '2026-11-29T10:00:00+00:00', etat: 'terminee',
  messages: [{ role: 'analyste', contenu: 'd1' }], questions: [], analyses: [], secrets: [], ...plus,
})
