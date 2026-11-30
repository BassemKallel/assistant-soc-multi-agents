// Comment un agent et ses constats se présentent à l'analyste.

const NOMS: Record<string, string> = { phishing: 'Phishing', web: 'Web', reseau: 'Réseau', synthese: 'Synthèse' }
export const nomAgent = (agent: string) => NOMS[agent] ?? agent

const HYPOTHESE = /^hypoth[eè]se/i

/** Les consignes demandent à l'agent d'annoncer ses hypothèses ; rien ne l'y oblige : le reste est un constat. */
export function separerHypotheses(constats: string[]) {
  const estHypothese = (c: string) => HYPOTHESE.test(c.trim())
  return {
    observes: constats.filter((c) => !estHypothese(c)),
    hypotheses: constats.filter(estHypothese).map((c) => c.replace(/^\s*hypoth[eè]se\s*:\s*/i, '')),
  }
}
