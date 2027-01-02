import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { api } from '../../shared/api'
import { AuthPage } from './AuthPage'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('AuthPage', () => {
  it('accepts an eight-character registration password', async () => {
    const register = vi.spyOn(api, 'register').mockResolvedValue({
      user: { id: 1, email: 'person@example.com', created_at: '2026-02-10T10:00:00' },
    })
    render(
      <MemoryRouter>
        <AuthPage mode="register" onAuthenticated={vi.fn()} />
      </MemoryRouter>,
    )

    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'person@example.com' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'A2!bcdef' } })
    fireEvent.change(screen.getByLabelText('Confirm password'), { target: { value: 'A2!bcdef' } })
    expect(screen.getByText(/at least 8 characters, including uppercase and lowercase/i)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))

    await waitFor(() => expect(register).toHaveBeenCalledWith('person@example.com', 'A2!bcdef', 'A2!bcdef'))
  })

  it('rejects a registration password that lacks a required character type', () => {
    const register = vi.spyOn(api, 'register')
    render(
      <MemoryRouter>
        <AuthPage mode="register" onAuthenticated={vi.fn()} />
      </MemoryRouter>,
    )

    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'person@example.com' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'password1!' } })
    fireEvent.change(screen.getByLabelText('Confirm password'), { target: { value: 'password1!' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))

    expect(screen.getByRole('alert').textContent).toBe('Include an uppercase letter.')
    expect(register).not.toHaveBeenCalled()
  })

  it('toggles password and confirmation visibility independently', () => {
    render(
      <MemoryRouter>
        <AuthPage mode="register" onAuthenticated={vi.fn()} />
      </MemoryRouter>,
    )

    const password = screen.getByLabelText('Password')
    const confirmation = screen.getByLabelText('Confirm password')
    fireEvent.click(screen.getByRole('button', { name: 'Show password' }))
    expect(password.getAttribute('type')).toBe('text')
    expect(confirmation.getAttribute('type')).toBe('password')

    fireEvent.click(screen.getByRole('button', { name: 'Show confirmation password' }))
    expect(confirmation.getAttribute('type')).toBe('text')
    fireEvent.click(screen.getByRole('button', { name: 'Hide password' }))
    expect(password.getAttribute('type')).toBe('password')
    expect(confirmation.getAttribute('type')).toBe('text')
  })

  it('does not reject shorter existing passwords before login', async () => {
    const login = vi.spyOn(api, 'login').mockRejectedValue(new Error('Invalid credentials.'))
    render(
      <MemoryRouter>
        <AuthPage mode="login" onAuthenticated={vi.fn()} />
      </MemoryRouter>,
    )

    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'person@example.com' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: '12345678' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    await waitFor(() => expect(login).toHaveBeenCalledWith('person@example.com', '12345678'))
    expect((await screen.findByRole('alert')).textContent).toBe('Invalid credentials.')
  })

  it('explains how to reactivate a deactivated account from either auth screen', () => {
    const loginView = render(
      <MemoryRouter>
        <AuthPage mode="login" onAuthenticated={vi.fn()} />
      </MemoryRouter>,
    )
    expect(screen.getByText(/use your existing password to reactivate it/i)).toBeTruthy()

    loginView.unmount()
    render(
      <MemoryRouter>
        <AuthPage mode="register" onAuthenticated={vi.fn()} />
      </MemoryRouter>,
    )
    expect(screen.getByText(/sign in with its existing password to reactivate it/i)).toBeTruthy()
  })
})
