import { useCallback, useEffect, useRef, useState } from 'react'
import type { KeyboardEvent, ReactNode } from 'react'
import { ConfirmationContext } from './confirmationContext'
import type { Confirm } from './confirmationContext'
import './ConfirmationDialog.css'

type PendingConfirmation = Parameters<Confirm>[0]

export function ConfirmationProvider({ children }: { children: ReactNode }) {
  const [pending, setPending] = useState<PendingConfirmation | null>(null)
  const resolveRef = useRef<((confirmed: boolean) => void) | null>(null)
  const cancelButtonRef = useRef<HTMLButtonElement>(null)
  const confirmButtonRef = useRef<HTMLButtonElement>(null)
  const returnFocusRef = useRef<HTMLElement | null>(null)

  const confirm = useCallback<Confirm>((options) => new Promise((resolve) => {
    resolveRef.current?.(false)
    if (document.activeElement instanceof HTMLElement) {
      returnFocusRef.current = document.activeElement
    }
    resolveRef.current = resolve
    setPending(options)
  }), [])

  const settle = useCallback((confirmed: boolean) => {
    const resolve = resolveRef.current
    resolveRef.current = null
    setPending(null)
    resolve?.(confirmed)
  }, [])

  useEffect(() => {
    if (pending) {
      cancelButtonRef.current?.focus()
    } else {
      returnFocusRef.current?.focus()
      returnFocusRef.current = null
    }
  }, [pending])

  function handleKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (event.key === 'Escape') {
      event.preventDefault()
      settle(false)
    } else if (event.key === 'Tab') {
      const first = cancelButtonRef.current
      const last = confirmButtonRef.current
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last?.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first?.focus()
      }
    }
  }

  return (
    <ConfirmationContext.Provider value={confirm}>
      {children}
      {pending && (
        <div className="confirmation-backdrop">
          <section
            className="confirmation-dialog"
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="confirmation-title"
            aria-describedby="confirmation-message"
            onKeyDown={handleKeyDown}
          >
            <h2 id="confirmation-title">{pending.title}</h2>
            <p id="confirmation-message">{pending.message}</p>
            <div className="confirmation-actions">
              <button
                ref={cancelButtonRef}
                type="button"
                className="confirmation-cancel"
                onClick={() => settle(false)}
              >
                {pending.cancelLabel ?? 'Cancel'}
              </button>
              <button
                ref={confirmButtonRef}
                type="button"
                className={pending.tone === 'danger' ? 'confirmation-submit confirmation-danger' : 'confirmation-submit'}
                onClick={() => settle(true)}
              >
                {pending.confirmLabel ?? 'Confirm'}
              </button>
            </div>
          </section>
        </div>
      )}
    </ConfirmationContext.Provider>
  )
}
