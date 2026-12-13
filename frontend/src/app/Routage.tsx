import { Navigate, Route, Routes } from 'react-router'
import Accueil from '../pages/Accueil/Accueil'
import Conversation from '../pages/Conversation/Conversation'
import Rapport from '../pages/Rapport/Rapport'
import Disposition from './Disposition'

export default function Routage() {
  return (
    <Routes>
      {/* Hors de la disposition : le rapport est un document, sans barre latérale. */}
      <Route path="conversations/:id/rapport/:numero" element={<Rapport />} />
      <Route element={<Disposition />}>
        <Route index element={<Accueil />} />
        <Route path="conversations/:id" element={<Conversation />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
