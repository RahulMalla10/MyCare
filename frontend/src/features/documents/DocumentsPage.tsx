import { useEffect, useState } from 'react'
import type { ChangeEvent, FormEvent } from 'react'
import { api } from '../../shared/api'
import { useConfirmation } from '../../shared/useConfirmation'
import { LoadingSkeleton } from '../../shared/LoadingSkeleton'
import type { DocumentDetail, DocumentFact, DocumentListItem } from '../../shared/api'
import { uploadDocumentsWithConfirmation } from '../../shared/uploadDocuments'
import type { DocumentUploadResult } from '../../shared/uploadDocuments'
import './DocumentsPage.css'

function formatDate(value: string | null): string {
  if (!value) return 'Date not recorded'
  const [year, month, day] = value.split('-').map(Number)
  if (!year || !month || !day) return value
  return new Date(year, month - 1, day).toLocaleDateString()
}

function extractionLabel(status: string): string {
  if (status === 'complete') return 'Text extracted'
  if (status === 'no_text') return 'No text found'
  if (status === 'failed') return 'Extraction failed'
  return 'Extraction pending'
}

function factIsReviewed(fact: DocumentFact): boolean {
  return fact.source_type === 'DOCUMENT_EXTRACTED' && fact.review_status === 'reviewed'
}

export function DocumentsPage() {
  const confirm = useConfirmation()
  const [documents, setDocuments] = useState<DocumentListItem[]>([])
  const [loading, setLoading] = useState(true)
  const [listError, setListError] = useState('')
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [detail, setDetail] = useState<DocumentDetail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')
  const [detailRetry, setDetailRetry] = useState(0)
  const [uploading, setUploading] = useState(false)
  const [uploadResults, setUploadResults] = useState<DocumentUploadResult[]>([])
  const [deletedNotice, setDeletedNotice] = useState('')
  const [editingLibrary, setEditingLibrary] = useState(false)
  const [selectedDocumentIds, setSelectedDocumentIds] = useState<Set<number>>(new Set())
  const [deletingSelected, setDeletingSelected] = useState(false)

  async function loadDocuments(showLoading = false) {
    if (showLoading) {
      setLoading(true)
      setListError('')
    }
    try {
      setDocuments(await api.listDocuments())
    } catch (error) {
      setListError(error instanceof Error ? error.message : 'Documents could not be loaded.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let active = true
    api.listDocuments()
      .then((items) => {
        if (active) setDocuments(items)
      })
      .catch((error: unknown) => {
        if (active) {
          setListError(error instanceof Error ? error.message : 'Documents could not be loaded.')
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    if (selectedId === null) {
      return
    }

    let active = true
    api.getDocument(selectedId)
      .then((document) => {
        if (active) setDetail(document)
      })
      .catch((error: unknown) => {
        if (active) {
          setDetailError(error instanceof Error ? error.message : 'Document could not be loaded.')
        }
      })
      .finally(() => {
        if (active) setDetailLoading(false)
      })

    return () => {
      active = false
    }
  }, [selectedId, detailRetry])

  async function uploadFiles(files: File[]) {
    setUploading(true)
    setUploadResults([])
    setDeletedNotice('')
    try {
      await uploadDocumentsWithConfirmation(files, confirm, setUploadResults)
    } finally {
      setUploading(false)
      await loadDocuments(true)
    }
  }

  function openDocument(id: number) {
    setDeletedNotice('')
    setDetail(null)
    setDetailError('')
    setDetailLoading(true)
    setSelectedId(id)
  }

  function retryDocument() {
    setDetailError('')
    setDetailLoading(true)
    setDetailRetry((retry) => retry + 1)
  }

  async function handleFilesSelected(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.currentTarget.files ?? [])
    event.currentTarget.value = ''
    if (files.length > 0 && await confirm({
      title: 'Upload documents?',
      message: `Add ${files.length === 1 ? 'this document' : `these ${files.length} documents`} to your library?`,
      confirmLabel: 'Upload',
    })) {
      void uploadFiles(files)
    }
  }

  function toggleLibraryEditing() {
    setEditingLibrary((editing) => !editing)
    setSelectedDocumentIds(new Set())
    setListError('')
  }

  function toggleDocumentSelection(documentId: number) {
    setSelectedDocumentIds((current) => {
      const updated = new Set(current)
      if (updated.has(documentId)) updated.delete(documentId)
      else updated.add(documentId)
      return updated
    })
  }

  function toggleSelectAllDocuments() {
    setSelectedDocumentIds((current) => current.size === documents.length
      ? new Set()
      : new Set(documents.map((document) => document.id)))
  }

  async function deleteSelectedDocuments() {
    const documentIds = Array.from(selectedDocumentIds)
    if (documentIds.length === 0 || deletingSelected) return
    const count = documentIds.length
    if (!(await confirm({
      title: `Delete ${count} ${count === 1 ? 'document' : 'documents'}?`,
      message: 'This removes the selected documents, uploaded files, and extracted records.',
      confirmLabel: 'Continue',
      tone: 'danger',
    }))) return
    if (!(await confirm({
      title: 'Confirm permanent deletion',
      message: `Permanently delete ${count} ${count === 1 ? 'document' : 'documents'} and their uploaded data?`,
      confirmLabel: `Delete ${count} ${count === 1 ? 'document' : 'documents'}`,
      tone: 'danger',
    }))) return

    setDeletingSelected(true)
    setListError('')
    try {
      const result = await api.deleteDocuments(documentIds)
      setDocuments((current) => current.filter((document) => !selectedDocumentIds.has(document.id)))
      setSelectedDocumentIds(new Set())
      setEditingLibrary(false)
      setDeletedNotice(
        `${result.deleted_count} ${result.deleted_count === 1 ? 'document' : 'documents'}, uploaded files, and extracted records were deleted.`,
      )
    } catch (error) {
      setListError(error instanceof Error ? error.message : 'The selected documents could not be deleted.')
    } finally {
      setDeletingSelected(false)
    }
  }

  const reviewedFacts = detail?.facts.filter(factIsReviewed) ?? []

  if (selectedId !== null) {
    return (
      <div className="documents-page">
        <button type="button" className="documents-back" onClick={() => {
          setSelectedId(null)
          void loadDocuments()
        }}>
          Back to documents
        </button>
        {detailLoading && <LoadingSkeleton label="Loading document" variant="rows" />}
        {detailError && (
          <div className="documents-notice documents-error" role="alert">
            <p>{detailError}</p>
            <button type="button" className="documents-secondary-button" onClick={retryDocument}>
              Retry
            </button>
          </div>
        )}
        {detail && (
          <DocumentReader
            document={detail}
            reviewedFacts={reviewedFacts}
            onUpdated={(updated) => {
              setDetail((current) => current ? { ...current, ...updated } : current)
              setDocuments((current) => current.map((item) => item.id === updated.id ? updated : item))
            }}
            onDeleted={(deletedId) => {
              setSelectedId(null)
              setDetail(null)
              setDocuments((current) => current.filter((item) => item.id !== deletedId))
              setUploadResults([])
              setDeletedNotice('The document, uploaded file, and extracted records were deleted.')
              void loadDocuments(true)
            }}
          />
        )}
        {!detailLoading && !detailError && !detail && (
          <p className="documents-status" role="status">This document is not available.</p>
        )}
      </div>
    )
  }

  return (
    <div className="documents-page">
      <header className="documents-heading">
        <div>
          <p className="documents-eyebrow">Your records</p>
          <h1 id="account-title">My documents</h1>
          <p className="documents-intro">Keep your medical documents together. Files are stored locally on this device.</p>
        </div>
      </header>
      {deletedNotice && <p className="documents-deletion-success" role="status">{deletedNotice}</p>}

      <section className="documents-upload" aria-labelledby="upload-title">
        <div>
          <h2 id="upload-title">Add documents</h2>
          <p>Choose PDF, JPG, or PNG files, up to 20 MB each. You can select more than one.</p>
        </div>
        <label className="documents-upload-button">
          <span>{uploading ? 'Uploading…' : 'Choose files'}</span>
          <input
            type="file"
            accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
            multiple
            disabled={uploading}
            onChange={handleFilesSelected}
            aria-label="Upload medical documents"
          />
        </label>
      </section>

      {uploading && <LoadingSkeleton label="Uploading selected files" variant="compact" />}
      {uploadResults.length > 0 && (
        <ul className="documents-upload-results" aria-label="Upload results">
          {uploadResults.map((result, index) => (
            <li className={result.success ? 'upload-success' : 'upload-failure'} key={`${result.filename}-${index}`}>
              <strong>{result.filename}:</strong> {result.message}
            </li>
          ))}
        </ul>
      )}

      <section className="documents-list-section" aria-labelledby="documents-list-title">
        <div className="documents-section-heading">
          <h2 id="documents-list-title">Your library</h2>
          {!loading && (
            <div className="documents-library-actions">
              <span>{documents.length} {documents.length === 1 ? 'document' : 'documents'}</span>
              {documents.length > 0 && (
                <button
                  type="button"
                  className="documents-library-edit-button"
                  onClick={toggleLibraryEditing}
                  disabled={deletingSelected}
                >
                  {editingLibrary ? 'Cancel' : 'Edit'}
                </button>
              )}
            </div>
          )}
        </div>
        {editingLibrary && documents.length > 0 && (
          <div className="documents-bulk-actions">
            <button type="button" className="documents-secondary-button" onClick={toggleSelectAllDocuments}>
              {selectedDocumentIds.size === documents.length ? 'Deselect all' : 'Select all'}
            </button>
            <span>{selectedDocumentIds.size} selected</span>
            <button
              type="button"
              className="document-delete-button"
              disabled={selectedDocumentIds.size === 0 || deletingSelected}
              onClick={() => void deleteSelectedDocuments()}
            >
              {deletingSelected ? 'Deleting…' : 'Delete selected'}
            </button>
          </div>
        )}
        {loading && <LoadingSkeleton label="Loading your documents" variant="rows" />}
        {listError && (
          <div className="documents-notice documents-error" role="alert">
            <p>{listError}</p>
            <button type="button" className="documents-secondary-button" onClick={() => void loadDocuments(true)}>
              Retry
            </button>
          </div>
        )}
        {!loading && !listError && documents.length === 0 && (
          <div className="documents-empty">
            <h3>No documents yet</h3>
            <p>Your library is private to your account. Choose a file above to add your first document.</p>
          </div>
        )}
        {!loading && !listError && documents.length > 0 && (
          <ul className="documents-list">
            {documents.map((document) => (
              <li key={document.id}>
                {editingLibrary ? (
                  <label className="document-list-item document-list-selectable">
                    <input
                      type="checkbox"
                      checked={selectedDocumentIds.has(document.id)}
                      onChange={() => toggleDocumentSelection(document.id)}
                      aria-label={`Select ${document.title}`}
                    />
                    <span className="document-list-main">
                      <strong>{document.title}</strong>
                      <span>{document.original_filename}</span>
                    </span>
                    <span className="document-list-meta">
                      <span>{document.category}</span>
                      <span>{formatDate(document.document_date)}</span>
                    </span>
                    <span className={`extraction-badge extraction-${document.extraction_status}`}>
                      {extractionLabel(document.extraction_status)}
                    </span>
                    <span className="document-fact-count">
                      {document.reviewed_fact_count} reviewed {document.reviewed_fact_count === 1 ? 'fact' : 'facts'}
                    </span>
                  </label>
                ) : (
                  <button
                    type="button"
                    className="document-list-item"
                    onClick={() => openDocument(document.id)}
                    aria-label={`Open ${document.title}`}
                  >
                    <span className="document-list-main">
                      <strong>{document.title}</strong>
                      <span>{document.original_filename}</span>
                    </span>
                    <span className="document-list-meta">
                      <span>{document.category}</span>
                      <span>{formatDate(document.document_date)}</span>
                    </span>
                    <span className={`extraction-badge extraction-${document.extraction_status}`}>
                      {extractionLabel(document.extraction_status)}
                    </span>
                    <span className="document-fact-count">
                      {document.reviewed_fact_count} reviewed {document.reviewed_fact_count === 1 ? 'fact' : 'facts'}
                    </span>
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}

type DocumentReaderProps = {
  document: DocumentDetail
  reviewedFacts: DocumentFact[]
  onUpdated: (document: DocumentListItem) => void
  onDeleted: (documentId: number) => void
}

function DocumentReader({ document, reviewedFacts, onUpdated, onDeleted }: DocumentReaderProps) {
  const confirm = useConfirmation()
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [error, setError] = useState('')
  const [title, setTitle] = useState(document.title)
  const [category, setCategory] = useState(document.category)
  const [documentDate, setDocumentDate] = useState(document.document_date ?? '')
  const fileUrl = api.documentFileUrl(document.id)
  const isImage = document.mime_type === 'image/jpeg' || document.mime_type === 'image/png'

  async function saveMetadata(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!(await confirm({
      title: 'Save document details?',
      message: 'Save your changes to this document?',
      confirmLabel: 'Save',
    }))) return
    setSaving(true)
    setError('')
    try {
      const updated = await api.updateDocument(document.id, {
        title: title.trim(),
        category: category.trim(),
        document_date: documentDate || null,
      })
      onUpdated(updated)
      setEditing(false)
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : 'Document details could not be saved.')
    } finally {
      setSaving(false)
    }
  }

  async function deleteDocument() {
    if (!(await confirm({
      title: 'Delete document?',
      message: 'This removes the document, its uploaded file, and all extracted records.',
      confirmLabel: 'Continue',
      tone: 'danger',
    }))) return
    if (!(await confirm({
      title: 'Confirm document deletion',
      message: 'Permanently delete this document and its uploaded data?',
      confirmLabel: 'Delete document',
      tone: 'danger',
    }))) return
    setDeleting(true)
    setError('')
    try {
      await api.deleteDocument(document.id)
      onDeleted(document.id)
    } catch (deleteError) {
      setError(deleteError instanceof Error ? deleteError.message : 'The document could not be deleted.')
      setDeleting(false)
    }
  }

  return (
    <article className="document-reader">
      <header className="document-reader-header">
        <p className="documents-eyebrow">Document details</p>
        <h1>{document.title}</h1>
        <p>{document.original_filename}</p>
        <div className="document-actions">
          <button type="button" className="documents-secondary-button documents-edit-button" onClick={() => {
            setTitle(document.title)
            setCategory(document.category)
            setDocumentDate(document.document_date ?? '')
            setEditing((current) => !current)
            setError('')
          }}>
            {editing ? 'Cancel edit' : 'Edit details'}
          </button>
          <button type="button" className="document-delete-button" disabled={deleting} onClick={() => void deleteDocument()}>
            {deleting ? 'Deleting…' : 'Delete document'}
          </button>
        </div>
      </header>
      {error && <p className="documents-notice documents-error" role="alert">{error}</p>}
      {editing && (
        <form className="document-edit-form" onSubmit={(event) => void saveMetadata(event)}>
          <label>
            Title
            <input required maxLength={200} value={title} onChange={(event) => setTitle(event.currentTarget.value)} />
          </label>
          <label>
            Category
            <input required maxLength={80} value={category} onChange={(event) => setCategory(event.currentTarget.value)} />
          </label>
          <label>
            Document date
            <input type="date" value={documentDate} onChange={(event) => setDocumentDate(event.currentTarget.value)} />
          </label>
          <button type="submit" className="documents-secondary-button" disabled={saving}>
            {saving ? 'Saving…' : 'Save details'}
          </button>
        </form>
      )}

      <dl className="document-metadata">
        <div><dt>Category</dt><dd>{document.category}</dd></div>
        <div><dt>Date</dt><dd>{formatDate(document.document_date)}</dd></div>
        <div><dt>Pages</dt><dd>{document.page_count}</dd></div>
        <div><dt>Extraction</dt><dd>{extractionLabel(document.extraction_status)}</dd></div>
      </dl>
      {document.extraction_error && (
        <p className="documents-notice documents-warning">{document.extraction_error}</p>
      )}

      <section className="document-reader-section" aria-labelledby="document-summary-title">
        <h2 id="document-summary-title">Summary from reviewed facts</h2>
        {reviewedFacts.length === 0 ? (
          <p>No reviewed summary is available for this document. No medical summary has been generated.</p>
        ) : (
          <ul className="reviewed-facts-list">
            {reviewedFacts.map((fact) => (
              <li key={fact.fact_id}>
                <div className="reviewed-fact-heading">
                  <strong>{fact.label}: {fact.value}{fact.unit ? ` ${fact.unit}` : ''}</strong>
                  <span>
                    {fact.fact_id} · {fact.review_status}
                    {fact.event_date ? ` · ${formatDate(fact.event_date)}` : ''}
                  </span>
                </div>
                <p>{fact.snippet}</p>
                <a href={`#document-page-${fact.page_no}`}>Source: page {fact.page_no}</a>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="document-reader-section" aria-labelledby="document-original-title">
        <div className="document-section-header">
          <h2 id="document-original-title">Original document</h2>
          <a href={fileUrl} target="_blank" rel="noreferrer">Open original</a>
        </div>
        {isImage ? (
          <img className="document-image-preview" src={fileUrl} alt={`Original document: ${document.title}`} />
        ) : (
          <iframe
            className="document-pdf-preview"
            src={fileUrl}
            title={`Original PDF: ${document.title}`}
            sandbox=""
          />
        )}
      </section>

      <section className="document-reader-section" aria-labelledby="document-text-title">
        <h2 id="document-text-title">Extracted text by page</h2>
        {document.pages.length === 0 ? (
          <p>The original is preserved, but no page text is available.</p>
        ) : (
          <div className="document-pages">
            {document.pages.map((page) => (
              <section id={`document-page-${page.page_no}`} className="document-page" key={page.page_no}>
                <h3>Page {page.page_no}</h3>
                {page.text ? <pre>{page.text}</pre> : <p>No text was extracted from this page.</p>}
              </section>
            ))}
          </div>
        )}
      </section>

      {document.facts.some((fact) => !factIsReviewed(fact)) && (
        <section className="document-reader-section" aria-labelledby="document-review-status-title">
          <h2 id="document-review-status-title">Other extracted facts</h2>
          <ul className="reviewed-facts-list">
            {document.facts.filter((fact) => !factIsReviewed(fact)).map((fact) => (
              <li key={fact.fact_id}>
                <strong>{fact.label}: {fact.value}</strong>
                <p>{fact.fact_id} · {fact.source_type} · {fact.review_status} · page {fact.page_no}</p>
                <p>{fact.snippet}</p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </article>
  )
}
