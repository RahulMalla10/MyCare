import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../../shared/api'
import { LoadingSkeleton } from '../../shared/LoadingSkeleton'
import type {
  DocumentMedicine,
  MedicineListResponse,
  MedicineReminderSuggestion,
  MedicineRecord,
  StripCheckResult,
  UnreviewedMedicineMention,
} from '../../shared/api'
import './MedicinesPage.css'

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback
}

function displayDate(value: string | null): string {
  if (!value) return 'Date not recorded'
  const [year, month, day] = value.split('-').map(Number)
  return new Date(year, month - 1, day).toLocaleDateString()
}

function medicineHeadingId(name: string): string {
  return `medicine-${name.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`
}

function statusLabel(status: DocumentMedicine['status']): string {
  switch (status) {
    case 'current':
      return 'Current in documented instructions'
    case 'historical':
      return 'Historical'
    case 'discontinued':
      return 'Discontinued in a clinician record'
    case 'uncertain':
      return 'Uncertain'
  }
}

function verdictLabel(verdict: StripCheckResult['verdict']): string {
  switch (verdict) {
    case 'not_found':
      return 'No matching medicine record'
    case 'stopped':
      return 'A stop instruction is documented'
    case 'course_finished':
      return 'The documented course has ended'
    case 'current':
      return 'Matches the latest documented strength'
    case 'current_check':
      return 'Needs confirmation against the records'
    case 'old_strength':
      return 'Matches an older documented strength'
    case 'strength_unknown':
      return 'Strength is not established by the records'
  }
}

function SourceReference({ record }: { record: MedicineRecord }) {
  const { source } = record
  return (
    <a
      className="medicines-source-link"
      href={`${api.documentFileUrl(source.document_id)}#page=${source.page_no}`}
      target="_blank"
      rel="noreferrer"
    >
      {source.document_title}, page {source.page_no}
      {record.event_date && ` · ${displayDate(record.event_date)}`}
    </a>
  )
}

function MedicineCard({ medicine }: { medicine: DocumentMedicine }) {
  const headingId = medicineHeadingId(medicine.name)
  return (
    <article className="medicine-card" aria-labelledby={headingId}>
      <header className="medicine-card-heading">
        <div>
          <h2 id={headingId}>{medicine.name}</h2>
          <p className={`medicine-status medicine-status-${medicine.status}`}>{statusLabel(medicine.status)}</p>
        </div>
      </header>

      {medicine.latest_instruction ? (
        <div className="medicine-current-record">
          <h3>Latest named instruction</h3>
          <p>{medicine.latest_instruction.value}</p>
          <SourceReference record={medicine.latest_instruction} />
        </div>
      ) : (
        <p className="medicine-muted">No reviewed clinician instruction was found.</p>
      )}

      {medicine.status_evidence
        && medicine.status_evidence.fact_id !== medicine.latest_instruction?.fact_id && (
          <div className="medicine-status-evidence">
            <p>Later continuation record: {medicine.status_evidence.value}</p>
            <SourceReference record={medicine.status_evidence} />
          </div>
        )}

      {medicine.needs_confirmation && (
        <aside className="medicine-confirmation" role="note">
          <strong>Records differ. Confirm the current details with a doctor or pharmacist.</strong>
          {medicine.patient_reports.map((report) => (
            <p key={report.fact_id}>
              Patient report ({displayDate(report.event_date)}): {report.value}.{' '}
              <SourceReference record={report} />
            </p>
          ))}
        </aside>
      )}

      {medicine.patient_reports.length > 0 && !medicine.needs_confirmation && (
        <div className="medicine-patient-reports">
          <h3>Patient reports (not clinician instructions)</h3>
          {medicine.patient_reports.map((report) => (
            <p key={report.fact_id}>
              {displayDate(report.event_date)}: {report.value}. <SourceReference record={report} />
            </p>
          ))}
        </div>
      )}

      {medicine.instruction_history.length > 0 && (
        <details className="medicine-history">
          <summary>Instruction history ({medicine.instruction_history.length})</summary>
          <ol>
            {medicine.instruction_history.map((instruction) => (
              <li key={instruction.fact_id}>
                <p>
                  <time dateTime={instruction.event_date ?? undefined}>
                    {displayDate(instruction.event_date)}
                  </time>
                  {' — '}
                  {instruction.label}: {instruction.value}
                </p>
                <SourceReference record={instruction} />
              </li>
            ))}
          </ol>
        </details>
      )}
      {medicine.course_end_date && (
        <p className="medicine-course-end">Documented course end: {displayDate(medicine.course_end_date)}</p>
      )}
    </article>
  )
}

function MedicineMentionCard({ mention }: { mention: UnreviewedMedicineMention }) {
  const navigate = useNavigate()
  const [showSourcePdf, setShowSourcePdf] = useState(false)
  const sourcePreviewId = `medicine-source-${mention.source.document_id}-${mention.source.page_no}-${medicineHeadingId(mention.name)}`

  function setReminderFromMention() {
    const suggestion: MedicineReminderSuggestion = {
      medicine_name: mention.name,
      instruction_quote: mention.excerpt,
      instruction_date: null,
      date_quote: null,
      timing_quote: null,
      suggested_time: null,
      frequency_quote: null,
      suggested_recurrence: null,
      source: mention.source,
    }
    navigate('/calendar', { state: { medicineReminder: suggestion } })
  }

  return (
    <li>
      <div className="medicine-mention-heading">
        <h3>{mention.name}</h3>
        <span>Unreviewed text</span>
      </div>
      <p className="medicine-mention-excerpt">“{mention.excerpt}”</p>
      <a
        className="medicines-source-link"
        href={`${api.documentFileUrl(mention.source.document_id)}#page=${mention.source.page_no}`}
        target="_blank"
        rel="noreferrer"
      >
        {mention.source.document_title}, page {mention.source.page_no}
        {mention.source.document_date && ` · ${displayDate(mention.source.document_date)}`}
      </a>
      <p className="medicine-mention-safety">
        Text match only. Check the PDF; this does not confirm a current medicine or schedule.
      </p>
      <button
        type="button"
        className="medicines-button"
        onClick={setReminderFromMention}
      >
        Set personal reminder
      </button>
      <button
        type="button"
        className="medicines-secondary-button"
        aria-expanded={showSourcePdf}
        aria-controls={sourcePreviewId}
        onClick={() => setShowSourcePdf((visible) => !visible)}
      >
        {showSourcePdf ? 'Hide source PDF' : 'View source PDF'}
      </button>
      {showSourcePdf && (
        <div
          className="medicine-source-preview"
          id={sourcePreviewId}
        >
          <iframe
            title={`${mention.source.document_title}, page ${mention.source.page_no}`}
            src={`${api.documentFileUrl(mention.source.document_id)}#page=${mention.source.page_no}`}
          />
        </div>
      )}
    </li>
  )
}

function UnreviewedMentions({ mentions }: { mentions: UnreviewedMedicineMention[] }) {
  return (
    <section className="medicines-section" aria-labelledby="unreviewed-mentions-title">
      <div className="medicines-section-heading">
        <div>
          <h2 id="unreviewed-mentions-title">Possible medicines in uploaded documents</h2>
          <p>Text matches need review. They are not confirmed instructions and do not affect medicine statuses or strip checks.</p>
        </div>
      </div>
      {mentions.length > 0 ? (
        <ul className="medicine-mention-list">
          {mentions.map((mention) => (
            <MedicineMentionCard
              key={`${mention.source.document_id}-${mention.source.page_no}-${mention.name}`}
              mention={mention}
            />
          ))}
        </ul>
      ) : (
        <p className="medicine-muted">No unreviewed medicine text matches were found.</p>
      )}
    </section>
  )
}

function MedicineComparison({ data }: { data: MedicineListResponse }) {
  const { comparison, medicines, patient_medicines: personal } = data
  const hasDifferences = comparison.missing.length + comparison.extra.length + comparison.different.length > 0

  return (
    <section className="medicines-section" aria-labelledby="medicine-comparison-title">
      <div className="medicines-section-heading">
        <div>
          <h2 id="medicine-comparison-title">Compare with your list</h2>
          <p>Your list is separate and does not change document-derived statuses.</p>
        </div>
      </div>
      {personal.length === 0 ? (
        <p className="medicine-muted">No personal medicine list yet. Add one in My history to compare.</p>
      ) : (
        <ul className="medicine-personal-list">
          {personal.map((item) => (
            <li key={item.id}>
              <strong>{item.name}</strong>
              <span>{[item.strength, item.frequency].filter(Boolean).join(' · ') || 'Details not entered'}</span>
              <span>{item.still_taking ? 'Reported as currently taking' : 'Not reported as currently taking'}</span>
            </li>
          ))}
        </ul>
      )}
      {hasDifferences ? (
        <ul className="medicine-comparison-list">
          {comparison.missing.map((name) => (
            <li key={`missing-${name}`}>
              <strong>{name}</strong> is in current document instructions but not in your personal list.
            </li>
          ))}
          {comparison.extra.map((name) => (
            <li key={`extra-${name}`}>
              <strong>{name}</strong> is in your personal list, with no current document instruction found.
            </li>
          ))}
          {comparison.different.map((item) => {
            const documented = medicines.find((medicine) => medicine.name === item.name)
            return (
              <li key={`different-${item.name}`}>
                <strong>{item.name}</strong>: your list says {[
                  item.patient_strength,
                  item.patient_frequency,
                  item.patient_still_taking ? 'reported taking' : 'not reported as taking',
                ].filter(Boolean).join(' · ')}; the latest document says {documented?.latest_instruction?.value ?? 'details not established'}.
                {documented?.latest_instruction && (
                  <>
                    {' '}<SourceReference record={documented.latest_instruction} />
                  </>
                )}
              </li>
            )
          })}
        </ul>
      ) : personal.length > 0 ? (
        <p className="medicine-muted">No differences were found in the entered details.</p>
      ) : null}
    </section>
  )
}

export function MedicinesPage() {
  const [data, setData] = useState<MedicineListResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  const [name, setName] = useState('')
  const [strength, setStrength] = useState('')
  const [check, setCheck] = useState<StripCheckResult | null>(null)
  const [checking, setChecking] = useState(false)
  const [checkError, setCheckError] = useState('')

  useEffect(() => {
    let active = true
    api.listMedicines()
      .then((result) => {
        if (active) {
          setData(result)
          setError('')
        }
      })
      .catch((loadError: unknown) => {
        if (active) setError(errorMessage(loadError, 'Medicine records could not be loaded.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [retry])

  async function submitStripCheck(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setChecking(true)
    setCheckError('')
    setCheck(null)
    try {
      setCheck(await api.checkMedicine({ name: name.trim(), strength: strength.trim() || null }))
    } catch (requestError) {
      setCheckError(errorMessage(requestError, 'The medicine could not be checked against your records.'))
    } finally {
      setChecking(false)
    }
  }

  if (loading) return <LoadingSkeleton label="Loading medicine records" variant="rows" />
  if (error || !data) {
    return (
      <div className="medicines-error" role="alert">
        <p>{error || 'Medicine records could not be loaded.'}</p>
        <button
          type="button"
          className="medicines-button"
          onClick={() => {
            setLoading(true)
            setError('')
            setRetry((value) => value + 1)
          }}
        >
          Retry
        </button>
      </div>
    )
  }

  return (
    <div className="medicines-page">
      <header className="medicines-heading">
        <p className="medicines-eyebrow">Reviewed document records</p>
        <h1>My medicines</h1>
        <p>Review dated instructions and sources. This list does not confirm what you currently take.</p>
      </header>

      <section className="medicines-section" aria-labelledby="document-medicines-title">
        <div className="medicines-section-heading">
          <div>
            <h2 id="document-medicines-title">Documented medicines</h2>
            <p>Historical instructions stay visible; conflicting records are not silently resolved.</p>
          </div>
        </div>
        {data.medicines.length > 0 ? (
          <div className="medicine-grid">
            {data.medicines.map((medicine) => (
              <MedicineCard key={medicine.name} medicine={medicine} />
            ))}
          </div>
        ) : (
          <p className="medicine-muted">No reviewed medicine instructions were found in your documents.</p>
        )}
      </section>

      <UnreviewedMentions mentions={data.unreviewed_mentions} />

      <MedicineComparison data={data} />

      <section className="medicines-section" aria-labelledby="strip-check-title">
        <div className="medicines-section-heading">
          <div>
            <h2 id="strip-check-title">Check a medicine strip</h2>
            <p>Compare its name and strength with reviewed records. This is not a safety or dose check.</p>
          </div>
        </div>
        <form className="medicine-check-form" onSubmit={(event) => void submitStripCheck(event)}>
          <label>
            Medicine name
            <input required maxLength={160} value={name} onChange={(event) => setName(event.currentTarget.value)} />
          </label>
          <label>
            Strength on the strip (optional)
            <input maxLength={120} value={strength} onChange={(event) => setStrength(event.currentTarget.value)} />
          </label>
          <button type="submit" className="medicines-button" disabled={checking}>
            {checking ? 'Checking…' : 'Compare with records'}
          </button>
        </form>
        {checkError && <p className="medicines-error" role="alert">{checkError}</p>}
        {check && (
          <div className="medicine-check-result" role="status" aria-live="polite">
            <h3>{verdictLabel(check.verdict)}</h3>
            <p>{check.message}</p>
            {check.medicine?.latest_instruction && (
              <p>
                Latest named record: {check.medicine.latest_instruction.value}.{' '}
                <SourceReference record={check.medicine.latest_instruction} />
              </p>
            )}
          </div>
        )}
      </section>
    </div>
  )
}
