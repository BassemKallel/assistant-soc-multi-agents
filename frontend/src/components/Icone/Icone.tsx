import './Icone.css'

const TRACES: Record<string, string> = {
  plus: 'M12 5v14M5 12h14',
  fleche: 'M12 19V5M6 11l6-6 6 6',
  bouclier: 'M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z',
  courriel: 'M5 5h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2zM3 7l9 6 9-6',
  web: 'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM3 9h18M8 13l2 2-2 2M13 17h4',
  reseau: 'M12 3a2 2 0 1 0 0 4 2 2 0 0 0 0-4zM5 17a2 2 0 1 0 0 4 2 2 0 0 0 0-4zM19 17a2 2 0 1 0 0 4 2 2 0 0 0 0-4zM12 7v5M12 12l-6 5M12 12l6 5',
}

export default function Icone({ nom }: { nom: string }) {
  return <svg viewBox="0 0 24 24" aria-hidden="true"><path d={TRACES[nom]} /></svg>
}
