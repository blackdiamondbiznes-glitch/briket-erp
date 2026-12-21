import React from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import { initTelegram } from './util'
import './styles.css'

// Telegram Mini App: ready() + expand() (fullscreen chaqirilmaydi — sarlavha ixchamlanadi)
initTelegram()

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
)
