import { useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../../shared/api'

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

export function AuthPage({ mode, onAuthenticated }: AuthPageProps) {
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [showPassword, setShowPassword] = useState(false)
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
      <section className="auth-card" aria-labelledby="auth-title">
        <div className="brand-mark" aria-hidden="true">M</div>
        <p className="eyebrow">Your private health records</p>
        <h1 id="auth-title">{mode === 'login' ? 'Welcome back' : 'Create your account'}</h1>
        <p className="auth-description">
          {mode === 'login'
            ? 'Sign in to review your health information. If you deactivated your account, use your existing password to reactivate it.'
            : 'Set up a private account for your health records. If you deactivated an account with this email, sign in with its existing password to reactivate it.'}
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
            <button
              type="button"
              className="password-toggle"
              onClick={() => setShowPassword((visible) => !visible)}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              aria-pressed={showPassword}
            >
              {showPassword ? 'Hide' : 'Show'}
            </button>
          </div>

          {mode === 'register' && (
            <>
              <label htmlFor="confirmation">Confirm password</label>
              <input
                id="confirmation"
                name="confirmation"
                type={showPassword ? 'text' : 'password'}
                autoComplete="new-password"
                value={confirmation}
                onChange={(event) => setConfirmation(event.target.value)}
                required
              />
              <p className="field-help">
                Use at least 8 characters, including uppercase and lowercase letters, a number, and a symbol.
              </p>
            </>
          )}

          {error && <p className="form-error" role="alert">{error}</p>}
          <button className="primary-button" type="submit" disabled={saving}>
            {saving ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}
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
