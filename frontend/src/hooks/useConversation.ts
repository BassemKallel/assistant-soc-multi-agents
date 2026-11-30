import { useCallback, useEffect, useRef, useState } from 'react'
import { useOutletContext } from 'react-router'
import { messageDe } from '../api/client'
import * as api from '../api/conversations'
import config from '../config.json'
import { demarrer, suivre, type Vif } from '../domain/progression'
import type { Conversation, Detail } from '../domain/types'

/**
 * La conversation désignée par l'adresse, son traitement en direct et l'historique.
 * `adresse` : l'identifiant lu dans l'URL ; `visite` : change à chaque navigation, même vers la même adresse ;
 * `allerA` : ouvrir l'adresse d'une conversation qu'on vient de créer.
 */
export function useConversation(adresse: string | null, visite: string, allerA: (id: string) => void) {
  const [liste, setListe] = useState<Conversation[]>([])
  const [detail, setDetail] = useState<Detail | null>(null)
  const [vif, setVif] = useState<Vif | null>(null)
  const [actif, setActif] = useState(false) // un flux est lu pour la conversation affichée
  const [envoi, setEnvoi] = useState(false) // une demande attend d'être acceptée par l'API
  const [probleme, setProbleme] = useState<string | null>(null)
  const affichee = useRef<string | null>(null) // un flux d'une conversation quittée ne doit rien changer ici
  const rate = useRef(false) // le chargement de la conversation affichée a échoué
  const vierge = useRef<Detail | null>(null) // créée sans qu'un message ait été accepté : le prochain essai la reprend

  const signaler = useCallback((e: unknown) => setProbleme(messageDe(e)), [])
  const rafraichirListe = useCallback(() => api.lister().then(setListe).catch(signaler), [signaler])
  const relire = useCallback(async (id: string) => {
    const d = await api.lire(id)
    if (affichee.current === id) setDetail(d)
    return d
  }, [])

  useEffect(() => void rafraichirListe(), [rafraichirListe])

  // Seule l'adresse ouvre une conversation. La garde protège le traitement en cours quand l'adresse change
  // parce qu'on vient de créer la conversation affichée. Après un échec, rouvrir la même adresse réessaie.
  useEffect(() => {
    if (adresse === affichee.current && !rate.current) return
    rate.current = false
    affichee.current = adresse
    setDetail(null)
    setVif(null)
    setActif(false)
    setEnvoi(false)
    setProbleme(null)
    if (adresse) {
      relire(adresse).catch((e) => {
        if (affichee.current !== adresse) return
        rate.current = true
        signaler(e)
      })
    }
  }, [adresse, visite, relire, signaler])

  // Une conversation rouverte pendant son traitement : on ne peut pas se rebrancher sur le flux, on relit.
  const enAttente = !!detail && detail.etat === 'en_cours' && !actif
  useEffect(() => {
    if (!enAttente) return
    const id = detail!.id
    const minuterie = setInterval(() => relire(id).then((d) => {
      if (affichee.current !== id) return
      setProbleme(null)
      if (d.etat === 'terminee' || d.etat === 'questions') setVif(null)
    }).catch((e) => { if (affichee.current === id) signaler(e) }), config.relectureMs)
    return () => clearInterval(minuterie)
  }, [enAttente, detail?.id, relire, signaler])

  async function suivreJusquAuBout(id: string, flux: api.Flux) {
    const ici = () => affichee.current === id
    try {
      for await (const e of flux) if (ici()) setVif((v) => v && suivre(v, e))
    } catch (e) {
      if (ici()) signaler(e)
    }
    try {
      const final = await relire(id)
      // La progression reste affichée après une erreur : elle dit quel agent a été interrompu.
      if (ici() && final.etat !== 'a_relancer') setVif(null)
    } catch (e) {
      if (ici()) {
        signaler(e)
        // État réel inconnu : tenue pour en cours, la saisie reste bloquée et la relecture périodique prend le relais.
        setDetail((d) => d && { ...d, etat: 'en_cours' })
      }
    }
    if (ici()) setActif(false)
    rafraichirListe()
  }

  /**
   * L'écran ne change que si l'API accepte la demande : rien de ce qui est saisi n'est perdu sur un refus.
   * `origine` : la conversation affichée quand l'analyste a agi. Rend vrai si la demande est acceptée.
   */
  async function traiter(origine: string | null, depart: Detail, demande: () => Promise<api.Flux>): Promise<boolean> {
    if (affichee.current === origine) {
      setProbleme(null)
      setEnvoi(true)
    }
    let flux: api.Flux
    try {
      flux = await demande()
    } catch (e) {
      if (affichee.current === origine) {
        setEnvoi(false)
        signaler(e)
        if (origine) relire(origine).catch(() => {}) // l'état a pu changer ailleurs
      }
      rafraichirListe()
      return false
    }
    if (affichee.current === origine) {
      setEnvoi(false)
      setDetail(depart)
      setVif((ancien) => demarrer(depart, ancien))
      setActif(true)
      if (origine !== depart.id) {
        affichee.current = depart.id
        allerA(depart.id)
      }
    }
    void suivreJusquAuBout(depart.id, flux)
    return true
  }

  async function envoyer(contenu: string): Promise<boolean> {
    const origine = affichee.current
    let base = detail ?? vierge.current
    if (!base) {
      setEnvoi(true)
      try {
        base = vierge.current = { ...(await api.creer()), etat: 'terminee', messages: [], questions: [], analyses: [], secrets: [] }
      } catch (e) {
        if (affichee.current === origine) {
          setEnvoi(false)
          signaler(e)
        }
        return false
      }
    }
    const depart: Detail = { ...base, messages: [...base.messages, { role: 'analyste', contenu }] }
    const acceptee = await traiter(origine, depart, () => api.envoyer(depart.id, contenu))
    if (acceptee && vierge.current?.id === depart.id) vierge.current = null
    return acceptee
  }

  const repondre = (reponses: Record<string, (string | null)[]>) =>
    traiter(affichee.current, detail!, () => api.reprendre(detail!.id, reponses))
  const relancer = () => traiter(affichee.current, detail!, () => api.relancer(detail!.id))

  return { liste, detail, vif, actif, envoi, probleme, envoyer, repondre, relancer }
}

/** La même conversation, vue par une page placée sous `Disposition`. */
export const useConversationAffichee = () => useOutletContext<ReturnType<typeof useConversation>>()
