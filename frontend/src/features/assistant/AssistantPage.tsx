import { useEffect, useState } from 'react'
import type { ChangeEvent, FormEvent } from 'react'
import { api } from '../../shared/api'
import { LoadingSkeleton } from '../../shared/LoadingSkeleton'
import type { AssistantMessage, AssistantSession, DocumentListItem } from '../../shared/api'
import { useConfirmation } from '../../shared/useConfirmation'
import { uploadDocumentsWithConfirmation } from '../../shared/uploadDocuments'
import type { DocumentUploadResult } from '../../shared/uploadDocuments'
import './AssistantPage.css'

type ChatAttachment = Pick<
  DocumentListItem,
  'id' | 'original_filename' | 'extraction_status' | 'extraction_error'
>

function formatDate(value: string | null): string {
  if (!value) return 'Date not recorded'
  const [year, month, day] = value.split('-').map(Number)
  return year && month && day ? new Date(year, month - 1, day).toLocaleDateString() : value
}

function sourceLabel(source: AssistantMessage['sources'][number]): string {
  return source.label.trim() || (
    source.document_id !== null ? `Document ${source.document_id}` : 'Patient-entered record'
  )
}

function statusLabel(message: AssistantMessage): string {
  switch (message.verification_status) {
    case 'urgent_notice': return 'Urgent notice'
    case 'verification_failed': return 'Answer not verified'
    case 'abstained': return 'Not enough information'
    case 'verified': return 'Record summary'
    default: return ''
  }
}

export function AssistantPage() {
  const confirm = useConfirmation()
  const [sessions, setSessions] = useState<AssistantSession[]>([])
  const [sessionId, setSessionId] = useState<number | null>(null)
  const [messages, setMessages] = useState<AssistantMessage[]>([])
  const [question, setQuestion] = useState('')
  const [loading, setLoading] = useState(true)
  const [sending, setSending] = useState(false)
  const [uploadingFiles, setUploadingFiles] = useState(false)
  const [uploadResults, setUploadResults] = useState<DocumentUploadResult[]>([])
  const [attachments, setAttachments] = useState<ChatAttachment[]>([])
  const [error, setError] = useState('')

  async function loadSessions() {
    try {
      setSessions(await api.listAssistantSessions())
      setError('')
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : 'Conversations could not be loaded.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let active = true
    api.listAssistantSessions()
      .then((items) => {
        if (active) setSessions(items)
      })
      .catch((loadError: unknown) => {
        if (active) {
          setError(loadError instanceof Error ? loadError.message : 'Conversations could not be loaded.')
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  async function openSession(id: number) {
    setLoading(true)
    setError('')
    try {
      const response = await api.getAssistantSession(id)
      setSessionId(id)
      setMessages(response.messages)
      setAttachments([])
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : 'This conversation could not be loaded.')
    } finally {
      setLoading(false)
    }
  }

  function startNewConversation() {
    setSessionId(null)
    setMessages([])
    setQuestion('')
    setAttachments([])
    setError('')
  }

  async function sendMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const content = question.trim()
    if (!content || sending || uploadingFiles) return

    setSending(true)
    setError('')
    try {
      const turn = attachments.length
        ? await api.sendAssistantMessage(content, sessionId, attachments.map(({ id }) => id))
        : await api.sendAssistantMessage(content, sessionId)
      setSessionId(turn.session_id)
      setMessages((current) => [...current, turn.user_message, turn.assistant_message])
      setQuestion('')
      await loadSessions()
    } catch (sendError) {
      setError(sendError instanceof Error ? sendError.message : 'Your question could not be sent.')
    } finally {
      setSending(false)
    }
  }

  async function handleFilesSelected(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.currentTarget.files ?? [])
    event.currentTarget.value = ''
    if (files.length === 0 || uploadingFiles) return
    if (!(await confirm({
      title: 'Add documents to your library?',
      message: `Upload ${files.length === 1 ? 'this document' : `these ${files.length} documents`} to My Library? Ask a question afterward to analyze your saved records.`,
      confirmLabel: 'Upload',
    }))) return

    setUploadingFiles(true)
    setUploadResults([])
    setError('')
    try {
      await uploadDocumentsWithConfirmation(files, confirm, (results) => {
        setUploadResults(results)
        setAttachments((current) => {
          const byId = new Map(current.map((item) => [item.id, item]))
          for (const result of results) {
            if (result.documentId === undefined) continue
            byId.set(result.documentId, {
              id: result.documentId,
              original_filename: result.filename,
              extraction_status: result.extractionStatus ?? 'pending',
              extraction_error: result.extractionError ?? null,
            })
          }
          return [...byId.values()]
        })
      })
    } finally {
      setUploadingFiles(false)
    }
  }

  async function clearConversations() {
    if (sessions.length === 0) return
    if (!(await confirm({
      title: 'Clear conversation history?',
      message: 'This permanently deletes all saved AI conversations and their source links. Your health records will not be changed.',
      confirmLabel: 'Clear conversations',
      tone: 'danger',
    }))) return

    setError('')
    try {
      await api.clearAssistantMessages()
      setSessions([])
      startNewConversation()
    } catch (clearError) {
      setError(clearError instanceof Error ? clearError.message : 'Conversations could not be cleared.')
    }
  }

  return (
    <div className="assistant-page">
      <header className="assistant-heading">
        <div>
          <p className="history-eyebrow">Ask MyCare</p>
          <h1>Ask MyCare</h1>
          <p>Ask general questions or get help understanding your saved health records.</p>
        </div>
        <button type="button" className="assistant-clear-button" onClick={() => void clearConversations()} disabled={!sessions.length}>
          Clear history
        </button>
      </header>

      <div className="assistant-layout">
        <aside className="assistant-sidebar" aria-label="Conversation history">
          <button type="button" className="assistant-new-button" onClick={startNewConversation}>
            New conversation
          </button>
          {loading && sessions.length === 0 ? (
            <LoadingSkeleton label="Loading conversations" variant="compact" />
          ) : sessions.length === 0 ? (
            <p className="assistant-muted">Your conversations will appear here.</p>
          ) : (
            <ul>
              {sessions.map((session) => (
                <li key={session.id}>
                  <button
                    type="button"
                    className={session.id === sessionId ? 'assistant-session active' : 'assistant-session'}
                    aria-current={session.id === sessionId ? 'page' : undefined}
                    onClick={() => void openSession(session.id)}
                  >
                    {session.title}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </aside>

        <section className="assistant-conversation" aria-label="Ask a health records question">
          {error && <p className="assistant-error" role="alert">{error}</p>}
          {loading && sessionId !== null ? (
            <LoadingSkeleton label="Loading conversation" variant="rows" />
          ) : messages.length === 0 ? (
            <div className="assistant-empty">
              <h2>What can I help with?</h2>
              <p>Ask a general question or ask about your documents and health history.</p>
            </div>
          ) : (
            <ol className="assistant-messages" aria-live="polite">
              {messages.map((message) => (
                <li key={message.id} className={`assistant-message ${message.role} ${message.verification_status}`}>
                  {message.role === 'assistant' && statusLabel(message) && (
                    <span className="assistant-status">{statusLabel(message)}</span>
                  )}
                  <p>{message.content}</p>
                  {message.sources.length > 0 && (
                    <details className="assistant-sources">
                      <summary>Sources ({message.sources.length})</summary>
                      <ul>
                        {message.sources.map((source) => (
                          <li key={source.citation_id}>
                            <strong>[{source.citation_id}] {sourceLabel(source)}</strong>
                            {source.source_date && <span> · {formatDate(source.source_date)}</span>}
                            {source.page_no !== null && <span> · Page {source.page_no}</span>}
                            <p>{source.excerpt}</p>
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                </li>
              ))}
            </ol>
          )}

          <form className="assistant-composer" onSubmit={(event) => void sendMessage(event)}>
            <label htmlFor="assistant-question">Your question</label>
            <textarea
              id="assistant-question"
              value={question}
              onChange={(event) => setQuestion(event.currentTarget.value)}
              maxLength={4000}
              rows={3}
              placeholder="For example: What did my latest visit note say?"
              disabled={sending || uploadingFiles}
            />
            <div className="assistant-composer-actions">
              <label className="assistant-add-documents" title="Add documents">
                <span aria-hidden="true">+</span>
                <input
                  type="file"
                  accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                  multiple
                  disabled={sending || uploadingFiles}
                  onChange={(event) => void handleFilesSelected(event)}
                  aria-label="Add documents"
                />
              </label>
              <button type="submit" className="primary-button" disabled={sending || uploadingFiles || !question.trim()}>
                {sending ? 'Thinking…' : uploadingFiles ? 'Uploading…' : 'Ask MyCare'}
              </button>
            </div>
          </form>
          {attachments.length > 0 && (
            <div className="assistant-attachments" aria-label="Attached documents">
              <p>Attached to your questions · files remain in My Library</p>
              <ul>
                {attachments.map((attachment) => (
                  <li key={attachment.id}>
                    <span>
                      <strong>{attachment.original_filename}</strong>
                      {attachment.extraction_status !== 'complete' && (
                        <small>
                          {attachment.extraction_error || 'Text extraction is still processing or unavailable.'}
                        </small>
                      )}
                    </span>
                    <button
                      type="button"
                      aria-label={`Remove ${attachment.original_filename} from this chat`}
                      title="Remove from this chat. The file remains in My Library."
                      onClick={() => setAttachments((current) =>
                        current.filter(({ id }) => id !== attachment.id))}
                      disabled={sending || uploadingFiles}
                    >
                      ×
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {uploadingFiles && <p className="assistant-upload-status" role="status">Uploading documents to My Library…</p>}
          {uploadResults.length > 0 && (
            <ul className="assistant-upload-results" aria-label="Chat document upload results">
              {uploadResults.map((result, index) => (
                <li className={result.success ? 'upload-success' : 'upload-failure'} key={`${result.filename}-${index}`}>
                  <strong>{result.filename}:</strong> {result.message}
                </li>
              ))}
            </ul>
          )}
          <p className="assistant-disclaimer">
            MyCare is not an emergency service or a substitute for professional care. Citations show the source, not a guarantee of interpretation.
          </p>
        </section>
      </div>
    </div>
  )
}
