import { useEffect, useState } from 'react'
import { Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import { AuthPage } from './features/auth/AuthPage'
import { AssistantPage } from './features/assistant/AssistantPage'
import { DashboardPage } from './features/dashboard/DashboardPage'
import { DocumentsPage } from './features/documents/DocumentsPage'
import { MyHistoryPage } from './features/history/MyHistoryPage'
import { MedicinesPage } from './features/medicines/MedicinesPage'
import { HealthTimelinePage } from './features/timeline/HealthTimelinePage'
import { PatientVisitSheetPage } from './features/visit/PatientVisitSheetPage'
import { api } from './shared/api'
import { ConfirmationProvider } from './shared/ConfirmationDialog'
import { useConfirmation } from './shared/useConfirmation'
import type { AuthUser, PatientProfile } from './shared/api'
import './App.css'

type Section = 'home' | 'documents' | 'history' | 'medicines' | 'assistant' | 'timeline' | 'visit'

function AppContent() {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [checking, setChecking] = useState(true)
  const [section, setSection] = useState<Section>('home')
  const [hasUnsavedChanges, setHasUnsavedChanges] = useState(false)
  const [accountMenuOpen, setAccountMenuOpen] = useState(false)
  const [profile, setProfile] = useState<PatientProfile | null>(null)
  const [profileError, setProfileError] = useState('')
  const [deactivationError, setDeactivationError] = useState('')
  const [deactivating, setDeactivating] = useState(false)
  const navigate = useNavigate()
  const confirm = useConfirmation()

  useEffect(() => {
    api.me()
      .then((response) => setUser(response.user))
      .catch(() => setUser(null))
      .finally(() => setChecking(false))
  }, [])

  async function confirmLeave(): Promise<boolean> {
    return !hasUnsavedChanges || confirm({
      title: 'Leave without saving?',
      message: 'You have unsaved changes. Leave this page and discard them?',
      confirmLabel: 'Leave page',
      tone: 'danger',
    })
  }

  async function changeSection(nextSection: Section) {
    if (nextSection === section || !(await confirmLeave())) return
    setHasUnsavedChanges(false)
    setSection(nextSection)
  }

  async function logout() {
    if (!(await confirmLeave())) return
    if (!(await confirm({
      title: 'Sign out?',
      message: 'Are you sure you want to sign out?',
      confirmLabel: 'Sign out',
    }))) return
    try {
      await api.logout()
    } finally {
      setUser(null)
      setHasUnsavedChanges(false)
      navigate('/login')
    }
  }

  async function openAccountMenu() {
    const shouldOpen = !accountMenuOpen
    setAccountMenuOpen(shouldOpen)
    if (shouldOpen) {
      try {
        setProfile(await api.getProfile())
        setProfileError('')
      } catch (error) {
        setProfileError(error instanceof Error ? error.message : 'Profile details could not be loaded.')
      }
    }
  }

  async function deactivateAccount() {
    if (!(await confirmLeave())) return
    if (!(await confirm({
      title: 'Deactivate account?',
      message: 'Your records and uploaded files will be retained, but you will no longer be able to sign in.',
      confirmLabel: 'Continue',
      tone: 'danger',
    }))) return
    if (!(await confirm({
      title: 'Confirm account deactivation',
      message: 'Deactivate this account and revoke all active sessions?',
      confirmLabel: 'Deactivate account',
      tone: 'danger',
    }))) return
    setDeactivationError('')
    setDeactivating(true)
    try {
      await api.deactivateAccount()
      setUser(null)
      setHasUnsavedChanges(false)
      navigate('/login')
    } catch (error) {
      setDeactivationError(error instanceof Error ? error.message : 'Your account could not be deactivated.')
    } finally {
      setDeactivating(false)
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
                <button type="button" className="account-brand" onClick={() => changeSection('home')} aria-label="MyCare home">
                  <span className="brand-mark" aria-hidden="true">M</span>
                  <span>MyCare</span>
                </button>
                <div className="account-header-actions">
                  <nav className="account-nav" aria-label="Your health records">
                    <button
                      type="button"
                      aria-current={section === 'home' ? 'page' : undefined}
                      onClick={() => changeSection('home')}
                    >
                      Home
                    </button>
                    <button
                      type="button"
                      aria-current={section === 'documents' ? 'page' : undefined}
                      onClick={() => changeSection('documents')}
                    >
                      My documents
                    </button>
                    <button
                      type="button"
                      aria-current={section === 'history' ? 'page' : undefined}
                      onClick={() => changeSection('history')}
                    >
                      My history
                    </button>
                    <button
                      type="button"
                      aria-current={section === 'medicines' ? 'page' : undefined}
                      onClick={() => changeSection('medicines')}
                    >
                      My medicines
                    </button>
                    <button
                      type="button"
                      aria-current={section === 'assistant' ? 'page' : undefined}
                      onClick={() => changeSection('assistant')}
                    >
                      Ask MyCare
                    </button>
                  </nav>
                  <div className="account-menu">
                    <button type="button" className="secondary-button" aria-expanded={accountMenuOpen} onClick={() => void openAccountMenu()}>
                      Account
                    </button>
                    {accountMenuOpen && (
                      <div className="account-menu-panel" role="region" aria-label="Account profile">
                        <h2>{profile?.full_name || 'Your account'}</h2>
                        <p>{user.email}</p>
                        <p>Joined {new Date(user.created_at).toLocaleDateString()}</p>
                        {profileError && <p className="account-menu-error" role="alert">{profileError}</p>}
                        {deactivationError && <p className="account-menu-error" role="alert">{deactivationError}</p>}
                        <button type="button" className="account-deactivate-button" disabled={deactivating} onClick={() => void deactivateAccount()}>
                          {deactivating ? 'Deactivating…' : 'Deactivate account'}
                        </button>
                        <p className="account-retention-note">Your records and uploaded files will be retained.</p>
                      </div>
                    )}
                  </div>
                  <button type="button" className="secondary-button" onClick={logout}>Sign out</button>
                </div>
              </header>
              <section className="account-content" aria-label={
                section === 'home'
                  ? 'Home'
                  : section === 'documents'
                  ? 'Document library'
                  : section === 'history'
                  ? 'My history'
                  : section === 'medicines'
                  ? 'My medicines'
                  : section === 'assistant'
                  ? 'Ask MyCare'
                  : section === 'timeline'
                  ? 'Health timeline'
                  : 'Visit sheet'
              }>
                {section === 'home'
                  ? <DashboardPage onNavigate={changeSection} />
                  : section === 'documents'
                  ? <DocumentsPage />
                  : section === 'history'
                  ? <MyHistoryPage onDirtyChange={setHasUnsavedChanges} />
                  : section === 'medicines'
                  ? <MedicinesPage />
                  : section === 'assistant'
                  ? <AssistantPage />
                  : section === 'timeline'
                  ? <HealthTimelinePage onNavigate={changeSection} />
                  : <PatientVisitSheetPage onNavigate={changeSection} />}
              </section>
            </main>
          ) : <Navigate to="/login" replace />
        }
      />
    </Routes>
  )
}

export default function App() {
  return (
    <ConfirmationProvider>
      <AppContent />
    </ConfirmationProvider>
  )
}
