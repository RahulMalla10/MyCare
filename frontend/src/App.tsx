import { useEffect, useState } from 'react'
import { Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import { AuthPage } from './features/auth/AuthPage'
import { api } from './shared/api'
import type { AuthUser } from './shared/api'
import './App.css'

function App() {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [checking, setChecking] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    api.me()
      .then((response) => setUser(response.user))
      .catch(() => setUser(null))
      .finally(() => setChecking(false))
  }, [])

  async function logout() {
    try {
      await api.logout()
    } finally {
      setUser(null)
      navigate('/login')
    }
  }

  if (checking) {
    return (
      <main className="loading-shell" role="status" aria-live="polite">
        <div className="brand-mark" aria-hidden="true">M</div>
        <p>Checking your account…</p>
      </main>
    )
  }

  return (
    <Routes>
      <Route
        path="/login"
        element={user ? <Navigate to="/" replace /> : <AuthPage mode="login" onAuthenticated={async () => {
          const response = await api.me()
          setUser(response.user)
        }} />}
      />
      <Route
        path="/register"
        element={user ? <Navigate to="/" replace /> : <AuthPage mode="register" onAuthenticated={() => undefined} />}
      />
      <Route
        path="/"
        element={
          user ? (
            <main className="account-shell">
              <header className="account-header">
                <div className="account-brand">
                  <div className="brand-mark" aria-hidden="true">M</div>
                  <span>MyCare</span>
                </div>
                <button type="button" className="secondary-button" onClick={logout}>Sign out</button>
              </header>
              <section className="account-content" aria-labelledby="account-title">
                <p className="eyebrow">Secure account</p>
                <h1 id="account-title">You are signed in</h1>
                <p>Milestone 4 authentication is ready. Patient portal features begin in the next milestone.</p>
              </section>
            </main>
          ) : <Navigate to="/login" replace />
        }
      />
    </Routes>
  )
}

export default App
