import DetailAnalyse from '../../components/DetailAnalyse/DetailAnalyse'
import Marque from '../../components/Marque/Marque'
import Reponse, { BadgeGravite } from '../../components/Reponse/Reponse'
import { nomAgent } from '../../domain/agents'
import { desarmer, greffonDesarmement } from '../../domain/desarmer'
import type { Echange } from '../../domain/echanges'
import { estIncomplete, texteConclusion } from '../../domain/progression'
import { analysePourRapport, cacherDansLeMarkdown, greffonSecretsCaches, redacteur } from '../../domain/rapport'

/**
 * Ce qui s'imprime. `secretsConnus` : les secrets de la conversation ; sans le message d'origine, ils sont cachés,
 * et rien de ce que l'analyste a saisi n'est repris tel quel.
 */
export default function Document({ echange, secretsConnus, avecMessage, creation }: {
  echange: Echange
  secretsConnus: string[]
  avecMessage: boolean
  creation: Date
}) {
  const secrets = avecMessage ? [] : secretsConnus
  const ecrire = redacteur(secrets)
  return (
    <>
      <header>
        <div className="entete"><Marque /><span className="mention">Confidentiel</span></div>
        <div className="entete">
          <h1>Rapport d'analyse</h1>
          <span className="mention">généré le {creation.toLocaleDateString('fr-FR')}</span>
        </div>
      </header>

      <div className="gravite"><BadgeGravite analyses={echange.analyses} /></div>

      {avecMessage && <section><h2>Message d'origine</h2><p className="saisi">{desarmer(echange.demande)}</p></section>}

      <section>
        <h2>Synthèse</h2>
        {/* Les secrets sont cherchés dans le texte source : le Markdown pourrait les couper en morceaux. */}
        <Reponse texte={cacherDansLeMarkdown(echange.reponse!, secrets)} greffons={[greffonDesarmement, greffonSecretsCaches]} />
      </section>

      {echange.analyses.map((a) => (
        <section key={a.agent}>
          <h2>Agent {nomAgent(a.agent)}</h2>
          <p className="mention">Évaluation : {texteConclusion(a.enveloppe, estIncomplete(a))}</p>
          <DetailAnalyse analyse={analysePourRapport(a, ecrire)} avecDonnees={avecMessage} />
        </section>
      ))}

      <footer className="mention">
        À vérifier par l'analyste : contenu produit avec un modèle de langage. Les adresses web et e-mail sont désarmées
        (hxxp, [.], [@]).
      </footer>
    </>
  )
}
