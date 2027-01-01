import { createContext } from 'react'

export type Confirm = (options: {
  title: string
  message: string
  confirmLabel?: string
  cancelLabel?: string
  tone?: 'default' | 'danger'
}) => Promise<boolean>

export const ConfirmationContext = createContext<Confirm | null>(null)
