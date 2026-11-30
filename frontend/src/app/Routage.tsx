import { Navigate, Route, Routes } from 'react-router'
import Accueil from '../pages/Accueil/Accueil'
import Conversation from '../pages/Conversation/Conversation'
import Disposition from './Disposition'

export default function Routage() {
  return (
    <Routes>
      <Route element={<Disposition />}>
        <Route index element={<Accueil />} />
        <Route path="conversations/:id" element={<Conversation />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
