// Le contrat de l'API : ARCHITECTURE.md §9.

export type Etat = 'en_cours' | 'terminee' | 'a_relancer' | 'questions'
export type Gravite = 'faible' | 'moyenne' | 'elevee' | 'critique'
export type Statut = 'termine' | 'besoin_infos' | 'hors_perimetre'

export interface Conclusion {
  agent: string
  statut: Statut
  gravite: Gravite | null
  confiance: number | null
}

export interface Enveloppe extends Conclusion {
  constats: string[]
  recommandations: string[]
  references: string[]
  infos_manquantes: string[]
}

export interface ResultatOutil {
  outil: string
  statut: 'ok' | 'rien_trouve' | 'format_non_reconnu'
  donnees: { adresses?: { adresse: string; categorie: string }[]; adresses_non_listees?: number }
}

export interface Analyse {
  agent: string
  tache: string
  demande: string
  precisions: { question: string; reponse: string | null }[]
  outils?: ResultatOutil[] // absent des conversations antérieures aux outils
  enveloppe: Enveloppe
}

export interface Question {
  id: string
  agent: string
  questions: string[]
}

export interface Conversation {
  id: string
  titre: string | null
  creee_le: string
}

export interface Message {
  role: 'analyste' | 'assistant'
  contenu: string
}

export interface Detail extends Conversation {
  etat: Etat
  messages: Message[]
  questions: Question[]
  analyses: Analyse[]
  secrets: string[] // les secrets reconnus par le masquage : le rapport les cache
}

export interface EvenementFlux {
  nom: string
  donnees: any
}
