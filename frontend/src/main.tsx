import '@fontsource/onest/400.css'
import '@fontsource/onest/500.css'
import '@fontsource/onest/600.css'
// Avant tout composant : les règles de chaque composant doivent l'emporter sur les règles communes.
import './styles/base.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import Routage from './app/Routage'

createRoot(document.getElementById('racine')!).render(
  <StrictMode><BrowserRouter><Routage /></BrowserRouter></StrictMode>,
)
