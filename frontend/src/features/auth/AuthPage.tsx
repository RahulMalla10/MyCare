import { useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../../shared/api'
import { ThemeToggle } from '../../shared/theme'

type AuthPageProps = {
  mode: 'login' | 'register'
  onAuthenticated: () => void | Promise<void>
}

const COMMON_PASSWORDS = new Set([
  'Password123!',
  'MyPassword123',
  'Qwerty123456',
  'Welcome12345',
  'Admin123456!',
  'Letmein12345',
  'Abcdefgh123!',
  'Healthcare123',
])

function registrationPasswordError(password: string): string {
  if (password.length < 8) return 'Password must be at least 8 characters.'
  if (password.length > 128) return 'Password is too long.'
  if (!/[A-Z]/.test(password)) return 'Include an uppercase letter.'
  if (!/[a-z]/.test(password)) return 'Include a lowercase letter.'
  if (!/[0-9]/.test(password)) return 'Include a number.'
  if (!/[^A-Za-z0-9\s]/.test(password)) return 'Include a symbol.'
  return ''
}

function PasswordVisibilityToggle({
  visible,
  label,
  onToggle,
}: {
  visible: boolean
  label: string
  onToggle: () => void
}) {
  return (
    <button
      type="button"
      className="password-toggle"
      onClick={onToggle}
      aria-label={`${visible ? 'Hide' : 'Show'} ${label}`}
      aria-pressed={visible}
    >
      <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
        {visible
          ? <><path d="M3 3l18 18" /><path d="M10.6 10.6a2 2 0 0 0 2.8 2.8" /><path d="M9.9 5.2A11.2 11.2 0 0 1 12 5c5 0 8.3 4.5 9 7-.3 1.1-1.1 2.3-2.3 3.3M6.2 6.2C4.4 7.4 3.4 9.2 3 12c.7 2.5 4 7 9 7 1 0 2-.2 2.9-.6" /></>
          : <><path d="M3 12c.7-2.5 4-7 9-7s8.3 4.5 9 7c-.7 2.5-4 7-9 7s-8.3-4.5-9-7Z" /><circle cx="12" cy="12" r="2.5" /></>}
      </svg>
    </button>
  )
}

export function AuthPage({ mode, onAuthenticated }: AuthPageProps) {
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirmationPassword, setShowConfirmationPassword] = useState(false)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    if (mode === 'login' && (!email.includes('@') || password.length === 0 || password.length > 128)) {
      setError('Invalid credentials.')
      return
    }
    if (mode === 'register' && !email.includes('@')) {
      setError('Enter a valid email address.')
      return
    }
    if (mode === 'register') {
      const passwordError = registrationPasswordError(password)
      if (passwordError) {
        setError(passwordError)
        return
      }
    }
    if (mode === 'register' && COMMON_PASSWORDS.has(password)) {
      setError('Password is too common.')
      return
    }
    if (mode === 'register' && password !== confirmation) {
      setError('Password confirmation does not match.')
      return
    }

    setSaving(true)
    try {
      if (mode === 'register') {
        await api.register(email, password, confirmation)
        navigate('/login')
        return
      } else {
        await api.login(email, password)
        await onAuthenticated()
      }
      navigate('/')
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'The request could not be completed.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <main className="auth-shell">
      <section className={`auth-card auth-card-${mode}`} aria-labelledby="auth-title">
        <div className="auth-toolbar">
          <img className="auth-logo" src="/mycare-logo.png" alt="MyCare" />
          <ThemeToggle />
        </div>
        <p className="eyebrow">Your private health records</p>
        <h1 id="auth-title">{mode === 'login' ? 'Welcome back' : 'Create your account'}</h1>
        <p className="auth-description">
          {mode === 'login'
            ? 'Sign in to review your health information.'
            : 'Set up a private account for your health records.'}
        </p>

        <form onSubmit={submit} noValidate>
          <label htmlFor="email">Email</label>
          <input
            id="email"
            name="email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
          />

          <label htmlFor="password">Password</label>
          <div className="password-field">
            <input
              id="password"
              name="password"
              type={showPassword ? 'text' : 'password'}
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
            />
            <PasswordVisibilityToggle
              visible={showPassword}
              label="password"
              onToggle={() => setShowPassword((visible) => !visible)}
            />
          </div>

          {mode === 'register' && (
            <>
              <label htmlFor="confirmation">Confirm password</label>
              <div className="password-field">
                <input
                  id="confirmation"
                  name="confirmation"
                  type={showConfirmationPassword ? 'text' : 'password'}
                  autoComplete="new-password"
                  value={confirmation}
                  onChange={(event) => setConfirmation(event.target.value)}
                  required
                />
                <PasswordVisibilityToggle
                  visible={showConfirmationPassword}
                  label="confirmation password"
                  onToggle={() => setShowConfirmationPassword((visible) => !visible)}
                />
              </div>
              <p className="field-help">
                Use at least 8 characters, including uppercase and lowercase letters, a number, and a symbol.
              </p>
            </>
          )}

          {error && <p className="form-error" role="alert">{error}</p>}
          <button className="primary-button" type="submit" disabled={saving}>
            {saving ? (
              <>
                <span>Working</span>
                <span className="loading-dots" aria-hidden="true"><i /><i /><i /></span>
              </>
            ) : mode === 'login' ? 'Sign in' : 'Create account'}
          </button>
        </form>

        <p className="auth-switch">
          {mode === 'login' ? 'New to MyCare?' : 'Already have an account?'}
          {' '}
          <button type="button" onClick={() => navigate(mode === 'login' ? '/register' : '/login')}>
            {mode === 'login' ? 'Create account' : 'Sign in'}
          </button>
        </p>
      </section>
    </main>
  )
}
