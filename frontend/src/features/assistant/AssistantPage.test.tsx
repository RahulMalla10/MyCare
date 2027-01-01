import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { api } from '../../shared/api'
import type {
  AssistantMessage,
  AssistantSession,
  AssistantTurn,
  DocumentUploadResponse,
} from '../../shared/api'
import { ConfirmationProvider } from '../../shared/ConfirmationDialog'
import { AssistantPage } from './AssistantPage'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

const session: AssistantSession = {
  id: 3,
  title: 'What does my record say?',
  created_at: '2026-02-10T10:00:00',
  updated_at: '2026-02-10T10:00:00',
}

const source = {
  citation_id: 'E001',
  source_type: 'DOCUMENT_EXTRACTED',
  source_date: '2026-02-10',
  document_id: 1,
  page_no: 1,
  patient_entry_type: null,
  patient_entry_id: null,
  label: 'Visit note',
  excerpt: 'The clinician documented a result.',
}

const userMessage: AssistantMessage = {
  id: 1,
  role: 'user',
  content: 'What does my record say?',
  verification_status: 'not_applicable',
  created_at: '2026-02-10T10:00:00',
  sources: [],
}

const assistantMessage: AssistantMessage = {
  id: 2,
  role: 'assistant',
  content: 'The note records the result. [E001]',
  verification_status: 'verified',
  created_at: '2026-02-10T10:00:01',
  sources: [source],
}

describe('AssistantPage', () => {
  it('sends questions, displays answer sources, and confirms permanent history clearing', async () => {
    vi.spyOn(api, 'listAssistantSessions')
      .mockResolvedValueOnce([])
      .mockResolvedValueOnce([session])
      .mockResolvedValueOnce([])
    vi.spyOn(api, 'sendAssistantMessage').mockResolvedValue({
      session_id: session.id,
      user_message: userMessage,
      assistant_message: assistantMessage,
    } satisfies AssistantTurn)
    const clear = vi.spyOn(api, 'clearAssistantMessages').mockResolvedValue({ status: 'cleared' })

    render(<ConfirmationProvider><AssistantPage /></ConfirmationProvider>)
    fireEvent.change(await screen.findByLabelText('Your question'), {
      target: { value: 'What does my record say?' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask MyCare' }))

    expect(await screen.findByText('The note records the result. [E001]')).toBeTruthy()
    fireEvent.click(screen.getByText('Sources (1)'))
    expect(await screen.findByText('The clinician documented a result.')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Clear history' }))
    const dialog = await screen.findByRole('alertdialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Clear conversations' }))

    await waitFor(() => expect(clear).toHaveBeenCalledOnce())
    expect(await screen.findByText('Your conversations will appear here.')).toBeTruthy()
  })

  it('attaches uploaded files to questions and removes them from chat without deleting them', async () => {
    vi.spyOn(api, 'listAssistantSessions').mockResolvedValue([])
    const uploadedDocument: DocumentUploadResponse = {
      id: 12,
      title: 'Lab report',
      category: 'laboratory',
      document_date: '2026-02-10',
      original_filename: 'labs.pdf',
      mime_type: 'application/pdf',
      extraction_status: 'complete',
      extraction_error: null,
      page_count: 1,
      created_at: '2026-02-10T10:00:00',
      reviewed_fact_count: 0,
      already_present: false,
    }
    const uploadDocument = vi.spyOn(api, 'uploadDocument').mockResolvedValue(uploadedDocument)
    const sendMessage = vi.spyOn(api, 'sendAssistantMessage').mockResolvedValue({
      session_id: session.id,
      user_message: userMessage,
      assistant_message: assistantMessage,
    })

    render(<ConfirmationProvider><AssistantPage /></ConfirmationProvider>)
    const file = new File(['lab report'], 'labs.pdf', { type: 'application/pdf' })
    fireEvent.change(await screen.findByLabelText('Add documents'), {
      target: { files: [file] },
    })
    const dialog = await screen.findByRole('alertdialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Upload' }))

    expect(await screen.findByText('labs.pdf:')).toBeTruthy()
    expect(await screen.findByRole('button', { name: 'Remove labs.pdf from this chat' })).toBeTruthy()
    expect(uploadDocument).toHaveBeenCalledWith(file)
    fireEvent.change(screen.getByLabelText('Your question'), {
      target: { value: 'What does this lab report say?' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask MyCare' }))

    await waitFor(() => expect(sendMessage).toHaveBeenCalledWith(
      'What does this lab report say?',
      null,
      [uploadedDocument.id],
    ))
    expect(await screen.findByText('The note records the result. [E001]')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Remove labs.pdf from this chat' }))
    expect(screen.queryByRole('button', { name: 'Remove labs.pdf from this chat' })).toBeNull()
    fireEvent.change(screen.getByLabelText('Your question'), {
      target: { value: 'What does my full record say?' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask MyCare' }))
    await waitFor(() => expect(sendMessage).toHaveBeenNthCalledWith(
      2,
      'What does my full record say?',
      session.id,
    ))
  })
})
