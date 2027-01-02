import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { api } from '../../shared/api'
import { ConfirmationProvider } from '../../shared/ConfirmationDialog'
import type { DocumentDetail, DocumentListItem } from '../../shared/api'
import { DocumentsPage } from './DocumentsPage'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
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
  async function confirmAction(label: string) {
    const dialog = await screen.findByRole('alertdialog')
    fireEvent.click(within(dialog).getByRole('button', { name: label }))
  }

  it('supports selecting multiple files and reports each upload result', async () => {
    const listDocuments = vi.spyOn(api, 'listDocuments').mockResolvedValue([])
    const uploadDocument = vi.spyOn(api, 'uploadDocument').mockImplementation(async (file) => ({
      ...document,
      original_filename: file.name,
      already_present: false,
    }))

    render(<ConfirmationProvider><DocumentsPage /></ConfirmationProvider>)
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
    await confirmAction('Upload')

    expect(await screen.findByText('first.pdf:')).toBeTruthy()
    expect(await screen.findByText('second.png:')).toBeTruthy()
    await waitFor(() => expect(uploadDocument).toHaveBeenCalledTimes(2))
    expect(listDocuments).toHaveBeenCalledTimes(2)
  })

  it('asks before replacing an exact duplicate and can keep the existing document', async () => {
    const file = new File(['same document'], 'visit_note.pdf', { type: 'application/pdf' })
    vi.spyOn(api, 'listDocuments').mockResolvedValue([document])
    vi.spyOn(api, 'uploadDocument').mockResolvedValue({ ...document, already_present: true })
    const replaceDocumentFile = vi.spyOn(api, 'replaceDocumentFile').mockResolvedValue(document)

    render(<ConfirmationProvider><DocumentsPage /></ConfirmationProvider>)
    fireEvent.change(screen.getByLabelText('Upload medical documents'), {
      target: { files: [file] },
    })
    await confirmAction('Upload')

    const duplicateDialog = await screen.findByRole('alertdialog')
    expect(duplicateDialog.textContent).toContain('Replace “visit_note.pdf”')
    fireEvent.click(within(duplicateDialog).getByRole('button', { name: "Don't upload" }))

    expect(await screen.findByText('Skipped; the existing document was kept.')).toBeTruthy()
    expect(replaceDocumentFile).not.toHaveBeenCalled()
  })

  it('replaces the existing document only after confirmation', async () => {
    const file = new File(['same document'], 'visit_note.pdf', { type: 'application/pdf' })
    vi.spyOn(api, 'listDocuments').mockResolvedValue([document])
    vi.spyOn(api, 'uploadDocument').mockResolvedValue({ ...document, already_present: true })
    const replaceDocumentFile = vi.spyOn(api, 'replaceDocumentFile').mockResolvedValue({
      ...document,
      reviewed_fact_count: 0,
    })

    render(<ConfirmationProvider><DocumentsPage /></ConfirmationProvider>)
    fireEvent.change(screen.getByLabelText('Upload medical documents'), {
      target: { files: [file] },
    })
    await confirmAction('Upload')
    await confirmAction('Replace')

    await waitFor(() => expect(replaceDocumentFile).toHaveBeenCalledWith(document.id, file))
    expect(await screen.findByText('Replaced the existing document.')).toBeTruthy()
  })

  it('shows reviewed fact provenance and page text in the reader', async () => {
    vi.spyOn(api, 'listDocuments').mockResolvedValue([document])
    vi.spyOn(api, 'getDocument').mockResolvedValue(documentDetail)

    render(<ConfirmationProvider><DocumentsPage /></ConfirmationProvider>)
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

    render(<ConfirmationProvider><DocumentsPage /></ConfirmationProvider>)
    expect((await screen.findByRole('alert')).textContent).toContain('Documents could not be loaded.')
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('No documents yet')).toBeTruthy()
    expect(listDocuments).toHaveBeenCalledTimes(2)
  })

  it('explains connection failures without showing an empty library', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

    render(<ConfirmationProvider><DocumentsPage /></ConfirmationProvider>)

    expect((await screen.findByRole('alert')).textContent).toContain(
      "MyCare couldn't reach the server. Check your connection and try again.",
    )
    expect(screen.queryByRole('heading', { name: 'No documents yet' })).toBeNull()
  })

  it('confirms document metadata edits and requires two confirmations to delete', async () => {
    let removed = false
    vi.spyOn(api, 'listDocuments').mockImplementation(async () => removed ? [] : [document])
    vi.spyOn(api, 'getDocument').mockResolvedValue(documentDetail)
    vi.spyOn(api, 'uploadDocument').mockResolvedValue({ ...document, already_present: false })
    const updateDocument = vi.spyOn(api, 'updateDocument').mockResolvedValue({
      ...document,
      title: 'Updated title',
      category: 'Lab report',
    })
    const deleteDocument = vi.spyOn(api, 'deleteDocument').mockImplementation(async () => {
      removed = true
      return { status: 'deleted' }
    })

    render(<ConfirmationProvider><DocumentsPage /></ConfirmationProvider>)
    fireEvent.change(screen.getByLabelText('Upload medical documents'), {
      target: { files: [new File(['record'], 'record.pdf', { type: 'application/pdf' })] },
    })
    await confirmAction('Upload')
    expect(await screen.findByText('Uploaded.')).toBeTruthy()

    fireEvent.click(await screen.findByRole('button', { name: 'Open Visit note' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Edit details' }))
    fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'Updated title' } })
    fireEvent.change(screen.getByLabelText('Category'), { target: { value: 'Lab report' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save details' }))

    await confirmAction('Save')
    await waitFor(() => expect(updateDocument).toHaveBeenCalledOnce())
    fireEvent.click(screen.getByRole('button', { name: 'Delete document' }))
    await confirmAction('Continue')
    await confirmAction('Delete document')
    await waitFor(() => expect(deleteDocument).toHaveBeenCalledOnce())
    expect(await screen.findByText('The document, uploaded file, and extracted records were deleted.')).toBeTruthy()
    expect(screen.queryByText('Uploaded.')).toBeNull()
  })

  it('selects and permanently deletes multiple library documents after two confirmations', async () => {
    const secondDocument = { ...document, id: 8, title: 'Lab report', original_filename: 'labs.pdf' }
    vi.spyOn(api, 'listDocuments').mockResolvedValue([document, secondDocument])
    const deleteDocuments = vi.spyOn(api, 'deleteDocuments').mockResolvedValue({
      status: 'deleted',
      deleted_count: 2,
    })

    render(<ConfirmationProvider><DocumentsPage /></ConfirmationProvider>)
    expect(await screen.findByRole('button', { name: 'Open Visit note' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Edit' }))
    fireEvent.click(screen.getByRole('button', { name: 'Select all' }))
    expect(screen.getByText('2 selected')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Delete selected' }))
    await confirmAction('Continue')
    await confirmAction('Delete 2 documents')

    await waitFor(() => expect(deleteDocuments).toHaveBeenCalledWith([7, 8]))
    expect(await screen.findByText(
      '2 documents, uploaded files, and extracted records were deleted.',
    )).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Open Visit note' })).toBeNull()
  })
})
