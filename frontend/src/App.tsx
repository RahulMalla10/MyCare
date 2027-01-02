import { useEffect, useRef, useState } from 'react'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { AuthPage } from './features/auth/AuthPage'
import { AssistantPage } from './features/assistant/AssistantPage'
import { CalendarPage } from './features/calendar/CalendarPage'
import { DashboardPage } from './features/dashboard/DashboardPage'
import { DocumentsPage } from './features/documents/DocumentsPage'
import { MyHistoryPage } from './features/history/MyHistoryPage'
import { MedicinesPage } from './features/medicines/MedicinesPage'
import { HealthTimelinePage } from './features/timeline/HealthTimelinePage'
import { PatientVisitSheetPage } from './features/visit/PatientVisitSheetPage'
import { api } from './shared/api'
import { ConfirmationProvider } from './shared/ConfirmationDialog'
import { LoadingSkeleton } from './shared/LoadingSkeleton'
import { useCalendarNotifications } from './shared/useCalendarNotifications'
import { useConfirmation } from './shared/useConfirmation'
import { ThemeProvider, ThemeToggle } from './shared/theme'
import type { AuthUser, PatientProfile } from './shared/api'
import './App.css'

type Section = 'home' | 'documents' | 'history' | 'medicines' | 'assistant' | 'timeline' | 'visit' | 'calendar'
type NavigationIcon = 'home' | 'documents' | 'history' | 'medicines' | 'timeline' | 'visit' | 'assistant'

const NAVIGATION_ITEMS: Array<{ section: Section; label: string; icon: NavigationIcon }> = [
  { section: 'home', label: 'Overview', icon: 'home' },
  { section: 'documents', label: 'My documents', icon: 'documents' },
  { section: 'history', label: 'My history', icon: 'history' },
  { section: 'medicines', label: 'My medicines', icon: 'medicines' },
  { section: 'timeline', label: 'My health journey', icon: 'timeline' },
  { section: 'visit', label: 'Visit sheet', icon: 'visit' },
  { section: 'assistant', label: 'Ask MyCare', icon: 'assistant' },
]

const NAVIGATION_LABELS: Record<Section, string> = {
  home: 'Overview',
  documents: 'My documents',
  history: 'My history',
  medicines: 'My medicines',
  assistant: 'Ask MyCare',
  timeline: 'My health journey',
  visit: 'Visit sheet',
  calendar: 'Calendar',
}

const NAVIGATION_ICON_PATHS: Record<NavigationIcon, string> = {
  home: 'M3 10.5 12 3l9 7.5V21h-6v-6H9v6H3z',
  documents: 'M6 3h8l4 4v14H6z M14 3v5h5 M9 12h6 M9 16h6',
  history: 'M3 12a9 9 0 1 0 2.64-6.36L3 8 M3 3v5h5 M12 7v5l3 2',
  medicines: 'M5.5 18.5a4 4 0 0 1 0-5.66l7.34-7.34a4 4 0 0 1 5.66 5.66l-7.34 7.34a4 4 0 0 1-5.66 0Z M9 10l5 5',
  timeline: 'M4 19h16 M6 16l4-4 3 2 5-7',
  visit: 'M6 3h12v18H6z M9 8h6 M9 12h6 M9 16h4',
  assistant: 'M4 5h16v12H8l-4 4z M8 9h8 M8 13h6',
}

const SECTION_BY_PATH: Record<string, Section> = {
  documents: 'documents',
  history: 'history',
  medicines: 'medicines',
  assistant: 'assistant',
  calendar: 'calendar',
  timeline: 'timeline',
  visit: 'visit',
}

function NavigationGlyph({ name }: { name: NavigationIcon }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d={NAVIGATION_ICON_PATHS[name]} />
    </svg>
  )
}

function AppContent() {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [checking, setChecking] = useState(true)
  const [hasUnsavedChanges, setHasUnsavedChanges] = useState(false)
  const [accountMenuOpen, setAccountMenuOpen] = useState(false)
  const [profile, setProfile] = useState<PatientProfile | null>(null)
  const [profileError, setProfileError] = useState('')
  const [deactivationError, setDeactivationError] = useState('')
  const [deactivating, setDeactivating] = useState(false)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [mobileNavigationOpen, setMobileNavigationOpen] = useState(false)
  const location = useLocation()
  const navigate = useNavigate()
  const confirm = useConfirmation()
  const section = SECTION_BY_PATH[location.pathname.replace(/^\/|\/$/g, '')] ?? 'home'
  const {
    dueReminders,
    reminderError,
    alarmSoundEnabled,
    alarmSoundError,
    changeAlarmSound,
    dismissReminders,
  } = useCalendarNotifications(user?.id ?? null)
  const sidebarRef = useRef<HTMLElement>(null)
  const mobileNavigationButtonRef = useRef<HTMLButtonElement>(null)
  const mobileNavigationWasOpen = useRef(false)
  const sessionCheckStarted = useRef(false)

  useEffect(() => {
    if (sessionCheckStarted.current) return
    sessionCheckStarted.current = true
    api.session()
      .then((response) => setUser(response.user))
      .catch(() => setUser(null))
      .finally(() => setChecking(false))
  }, [])

  useEffect(() => {
    if (!hasUnsavedChanges) return undefined
    const warnBeforeLeaving = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', warnBeforeLeaving)
    return () => window.removeEventListener('beforeunload', warnBeforeLeaving)
  }, [hasUnsavedChanges])

  useEffect(() => {
    if (!mobileNavigationOpen) {
      if (mobileNavigationWasOpen.current) mobileNavigationButtonRef.current?.focus()
      mobileNavigationWasOpen.current = false
      return undefined
    }

    mobileNavigationWasOpen.current = true
    const focusable = () => [
      ...sidebarRef.current?.querySelectorAll<HTMLElement>('[data-mobile-nav-focusable]') ?? [],
    ]
    focusable()[0]?.focus()

    function handleNavigationKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setMobileNavigationOpen(false)
        return
      }
      if (event.key !== 'Tab') return

      const items = focusable()
      const first = items[0]
      const last = items.at(-1)
      if (!first || !last) return
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }

    document.addEventListener('keydown', handleNavigationKeyDown)
    return () => document.removeEventListener('keydown', handleNavigationKeyDown)
  }, [mobileNavigationOpen])

  async function confirmLeave(): Promise<boolean> {
    return !hasUnsavedChanges || confirm({
      title: 'Leave without saving?',
      message: 'You have unsaved changes. Leave this page and discard them?',
      confirmLabel: 'Leave page',
      tone: 'danger',
    })
  }

  async function changeSection(nextSection: Section) {
    const target = nextSection === 'home' ? '/' : `/${nextSection}`
    if (location.pathname === target) {
      setMobileNavigationOpen(false)
      return
    }
    if (!(await confirmLeave())) return
    setHasUnsavedChanges(false)
    setMobileNavigationOpen(false)
    navigate(target)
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
      message: 'Your records and uploaded files will be retained. You can reactivate this account later by signing in with your existing password.',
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
      <main className="loading-shell">
        <img className="brand-mark" src="/mycare-symbol.png" alt="" />
        <LoadingSkeleton label="Checking your account" variant="compact" />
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
        path="/*"
        element={
          user ? (
            <div className={`account-shell${sidebarCollapsed ? ' account-sidebar-collapsed' : ''}`}>
              {mobileNavigationOpen && (
                <button
                  type="button"
                  className="account-nav-backdrop"
                  tabIndex={-1}
                  aria-label="Close navigation"
                  onClick={() => setMobileNavigationOpen(false)}
                />
              )}
              <aside
                ref={sidebarRef}
                id="primary-navigation"
                className={`account-sidebar${sidebarCollapsed ? ' account-sidebar-collapsed' : ''}${mobileNavigationOpen ? ' account-sidebar-open' : ''}`}
                aria-label="Primary navigation"
              >
                <div className="account-sidebar-top">
                  <button
                    type="button"
                    className="account-brand"
                    onClick={() => void changeSection('home')}
                    aria-label="MyCare home"
                    data-mobile-nav-focusable
                  >
                  <img className="brand-mark" src="/mycare-symbol.png" alt="" />
                    <span className="account-sidebar-brand-name">MyCare</span>
                  </button>
                  <button
                    type="button"
                    className="account-sidebar-collapse"
                    aria-label={sidebarCollapsed ? 'Expand navigation' : 'Collapse navigation'}
                    title={sidebarCollapsed ? 'Expand navigation' : 'Collapse navigation'}
                    aria-expanded={!sidebarCollapsed}
                    onClick={() => setSidebarCollapsed((collapsed) => !collapsed)}
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                      <path d={sidebarCollapsed ? 'm9 5 7 7-7 7' : 'm15 5-7 7 7 7'} />
                    </svg>
                  </button>
                </div>
                <nav className="account-nav" aria-label="Your health records">
                  {NAVIGATION_ITEMS.map((item) => (
                    <button
                      type="button"
                      key={item.section}
                      aria-current={section === item.section ? 'page' : undefined}
                      aria-label={sidebarCollapsed ? item.label : undefined}
                      title={sidebarCollapsed ? item.label : undefined}
                      data-mobile-nav-focusable
                      onClick={() => void changeSection(item.section)}
                    >
                      <NavigationGlyph name={item.icon} />
                      <span className="account-nav-label">{item.label}</span>
                    </button>
                  ))}
                </nav>
                <p className="account-sidebar-note">Your health records, organized in one place.</p>
              </aside>
              <div className="account-main">
                <header className="account-header">
                  <div className="account-header-context">
                    <button
                      ref={mobileNavigationButtonRef}
                      type="button"
                      className="mobile-nav-toggle"
                      aria-label={mobileNavigationOpen ? 'Close navigation' : 'Open navigation'}
                      aria-expanded={mobileNavigationOpen}
                      aria-controls="primary-navigation"
                      onClick={() => setMobileNavigationOpen((open) => !open)}
                    >
                      <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                        <path d={mobileNavigationOpen ? 'm6 6 12 12M18 6 6 18' : 'M4 7h16M4 12h16M4 17h16'} />
                      </svg>
                    </button>
                    <button type="button" className="account-mobile-brand" onClick={() => void changeSection('home')} aria-label="MyCare home">
                      <img className="brand-mark" src="/mycare-symbol.png" alt="" />
                      <span>MyCare</span>
                    </button>
                    <div className="account-breadcrumb" aria-label={`Current page: ${NAVIGATION_LABELS[section]}`}>
                      <span>MyCare</span>
                      <span aria-hidden="true">/</span>
                      <strong>{NAVIGATION_LABELS[section]}</strong>
                    </div>
                  </div>
                  <div className="account-header-actions">
                    <ThemeToggle />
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
                          <p className="account-retention-note">Your records and uploaded files will be retained. Sign in with your existing password to reactivate this account.</p>
                        </div>
                      )}
                    </div>
                    <button type="button" className="secondary-button" onClick={() => void logout()}>Sign out</button>
                  </div>
                </header>
                {dueReminders.length > 0 && (
                  <aside className="calendar-reminder-alert" role="status" aria-live="polite">
                    <p>
                      {dueReminders.length === 1
                        ? `Your personal reminder is due: ${dueReminders[0].title}`
                        : `${dueReminders.length} personal reminders are due in your calendar.`}
                    </p>
                    <button type="button" onClick={dismissReminders}>Dismiss</button>
                  </aside>
                )}
                {reminderError && (
                  <p className="calendar-reminder-error" role="alert">
                    In-app reminder alerts are temporarily unavailable: {reminderError}
                  </p>
                )}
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
                    : section === 'calendar'
                    ? 'Calendar'
                    : 'Visit sheet'
                }>
                  {section === 'home'
                    ? <DashboardPage
                      onNavigate={changeSection}
                      onDirtyChange={setHasUnsavedChanges}
                      alarmSoundEnabled={alarmSoundEnabled}
                      alarmSoundError={alarmSoundError}
                      onAlarmSoundChange={changeAlarmSound}
                    />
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
                    : section === 'calendar'
                    ? <CalendarPage
                      expanded
                      onDirtyChange={setHasUnsavedChanges}
                      onReturnHome={() => void changeSection('home')}
                      alarmSoundEnabled={alarmSoundEnabled}
                      alarmSoundError={alarmSoundError}
                      onAlarmSoundChange={changeAlarmSound}
                    />
                    : <PatientVisitSheetPage onNavigate={changeSection} />}
                </section>
              </div>
            </div>
          ) : <Navigate to="/login" replace />
        }
      />
    </Routes>
  )
}

export default function App() {
  return (
    <ConfirmationProvider>
      <ThemeProvider>
        <AppContent />
      </ThemeProvider>
    </ConfirmationProvider>
  )
}
