import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { api } from '../../shared/api'
import type { DocumentDetail, DocumentListItem } from '../../shared/api'
import { DocumentsPage } from './DocumentsPage'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

const document: DocumentListItem = {
  id: 7,
  title: 'Visit note',
  category: 'visit note',
  document_date: '2026-02-10',
  original_filename: 'visit_note.pdf',
  mime_type: 'application/pdf',
  extraction_status: 'complete',
  extraction_error: null,
  page_count: 1,
  created_at: '2026-02-10T10:00:00',
  reviewed_fact_count: 1,
}

const documentDetail: DocumentDetail = {
  ...document,
  summary_available: true,
  pages: [{ page_no: 1, text: 'Visit record details.' }],
  facts: [
    {
      fact_id: 'FACT-1',
      category: 'visit',
      label: 'Visit note',
      value: 'Recorded information',
      unit: '',
      event_date: '2026-02-10',
      page_no: 1,
      snippet: 'Visit record details.',
      statement_type: 'recorded',
      source_type: 'DOCUMENT_EXTRACTED',
      review_status: 'reviewed',
    },
  ],
}

describe('DocumentsPage', () => {
  it('supports selecting multiple files and reports each upload result', async () => {
    const listDocuments = vi.spyOn(api, 'listDocuments').mockResolvedValue([])
    const uploadDocument = vi.spyOn(api, 'uploadDocument').mockImplementation(async (file) => ({
      ...document,
      original_filename: file.name,
      already_present: false,
    }))

    render(<DocumentsPage />)
    expect(await screen.findByText('No documents yet')).toBeTruthy()

    const input = screen.getByLabelText('Upload medical documents')
    fireEvent.change(input, {
      target: {
        files: [
          new File(['first'], 'first.pdf', { type: 'application/pdf' }),
          new File(['second'], 'second.png', { type: 'image/png' }),
        ],
      },
    })

    expect(await screen.findByText('first.pdf:')).toBeTruthy()
    expect(await screen.findByText('second.png:')).toBeTruthy()
    await waitFor(() => expect(uploadDocument).toHaveBeenCalledTimes(2))
    expect(listDocuments).toHaveBeenCalledTimes(2)
  })

  it('shows reviewed fact provenance and page text in the reader', async () => {
    vi.spyOn(api, 'listDocuments').mockResolvedValue([document])
    vi.spyOn(api, 'getDocument').mockResolvedValue(documentDetail)

    render(<DocumentsPage />)
    fireEvent.click(await screen.findByRole('button', { name: 'Open Visit note' }))

    expect(await screen.findByRole('heading', { name: 'Summary from reviewed facts' })).toBeTruthy()
    expect(screen.getByText(/FACT-1 · reviewed/)).toBeTruthy()
    expect(screen.getAllByText('Visit record details.')).toHaveLength(2)
    expect(screen.getByTitle('Original PDF: Visit note')).toBeTruthy()
  })

  it('offers retry when the document list cannot be loaded', async () => {
    const listDocuments = vi.spyOn(api, 'listDocuments')
      .mockRejectedValueOnce(new Error('Documents could not be loaded.'))
      .mockResolvedValueOnce([])

    render(<DocumentsPage />)
    expect((await screen.findByRole('alert')).textContent).toContain('Documents could not be loaded.')
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('No documents yet')).toBeTruthy()
    expect(listDocuments).toHaveBeenCalledTimes(2)
  })
})
