import { api } from '../../shared/api'
import { buildHealthTimeline, formatRecordDate, upcomingVisits } from '../../shared/patientRecords'
import { usePatientRecords } from '../../shared/usePatientRecords'
import type { TimelineItem } from '../../shared/patientRecords'
import './DashboardPage.css'

export type PortalSection = 'documents' | 'history' | 'medicines' | 'assistant' | 'timeline' | 'visit'

type DashboardPageProps = {
  onNavigate: (section: PortalSection) => void
}

function SourceLink({ item }: { item: TimelineItem }) {
  if (!item.documentId) return <span>{item.sourceLabel}</span>
  return (
    <a href={api.documentFileUrl(item.documentId)} target="_blank" rel="noreferrer">
      {item.sourceLabel}
    </a>
  )
}

export function DashboardPage({ onNavigate }: DashboardPageProps) {
  const { records, loading, error, retry } = usePatientRecords()

  if (loading) return <p className="dashboard-status" role="status">Loading your health dashboard…</p>
  if (error || !records) {
    return (
      <div className="dashboard-error" role="alert">
        <p>{error || 'Your health dashboard could not be loaded.'}</p>
        <button type="button" className="dashboard-button" onClick={retry}>Retry</button>
      </div>
    )
  }

  const timeline = buildHealthTimeline(records)
  const nextFollowUps = upcomingVisits(records.doctor_visits)
  const hasProfileDetails = Boolean(
    records.profile?.full_name
    || records.profile?.date_of_birth
    || records.profile?.birth_year
    || records.profile?.emergency_contact,
  )
  const isEmpty = !hasProfileDetails
    && records.document_count === 0
    && records.facts.length === 0
    && records.history_entries.length === 0
    && records.patient_medicines.length === 0
    && records.doctor_visits.length === 0

  return (
    <div className="dashboard-page">
      <header className="dashboard-heading">
        <p className="dashboard-eyebrow">Welcome to MyCare</p>
        <h1>Your health, in one place.</h1>
        <p>Keep your records organized and prepare for conversations with your care team.</p>
      </header>

      {isEmpty && (
        <section className="dashboard-empty" aria-labelledby="dashboard-empty-title">
          <h2 id="dashboard-empty-title">Your records are empty</h2>
          <p>Add a document or enter information in My History when you’re ready. MyCare will not fill in missing health details.</p>
          <button type="button" className="dashboard-button" onClick={() => onNavigate('documents')}>Add a document</button>
        </section>
      )}

      <section className="dashboard-stats" aria-label="Your record counts">
        <div><strong>{records.document_count}</strong><span>{records.document_count === 1 ? 'document' : 'documents'}</span></div>
        <div><strong>{records.facts.length}</strong><span>{records.facts.length === 1 ? 'reviewed fact' : 'reviewed facts'}</span></div>
        <div><strong>{nextFollowUps.length}</strong><span>{nextFollowUps.length === 1 ? 'upcoming follow-up' : 'upcoming follow-ups'}</span></div>
      </section>

      <section className="dashboard-section" aria-labelledby="dashboard-links-title">
        <div className="dashboard-section-heading">
          <h2 id="dashboard-links-title">Your records</h2>
          <p>Open a section to review or update your information.</p>
        </div>
        <div className="dashboard-cards">
          <button type="button" className="dashboard-card" onClick={() => onNavigate('documents')}>
            <strong>My documents</strong>
            <span>Upload and review your medical files.</span>
            <span className="dashboard-card-link">Open documents</span>
          </button>
          <button type="button" className="dashboard-card" onClick={() => onNavigate('history')}>
            <strong>My history</strong>
            <span>Manage personal details, history, and appointments.</span>
            <span className="dashboard-card-link">Open history</span>
          </button>
          <button type="button" className="dashboard-card" onClick={() => onNavigate('medicines')}>
            <strong>My medicines</strong>
            <span>Review dated records and patient-reported medicines.</span>
            <span className="dashboard-card-link">Open medicines</span>
          </button>
          <button type="button" className="dashboard-card" onClick={() => onNavigate('timeline')}>
            <strong>Health timeline</strong>
            <span>Review dated facts, lab results, measurements, and visits.</span>
            <span className="dashboard-card-link">Open timeline</span>
          </button>
          <button type="button" className="dashboard-card" onClick={() => onNavigate('visit')}>
            <strong>Visit sheet</strong>
            <span>Prepare a printable, source-linked summary for a visit.</span>
            <span className="dashboard-card-link">Prepare visit sheet</span>
          </button>
          <button type="button" className="dashboard-card" onClick={() => onNavigate('assistant')}>
            <strong>Ask MyCare</strong>
            <span>Ask about your records and see the sources.</span>
            <span className="dashboard-card-link">Ask a question</span>
          </button>
        </div>
      </section>

      <section className="dashboard-section" aria-labelledby="dashboard-followups-title">
        <div className="dashboard-section-heading">
          <h2 id="dashboard-followups-title">Upcoming follow-ups</h2>
          <p>Only follow-ups you entered are shown here.</p>
        </div>
        {nextFollowUps.length === 0 ? (
          <p className="dashboard-empty-note">No upcoming follow-ups have been recorded.</p>
        ) : (
          <ul className="dashboard-followup-list">
            {nextFollowUps.map((visit) => (
              <li key={visit.id}>
                <strong>{visit.doctor_name} · {visit.institution_name}</strong>
                <span>{formatRecordDate(visit.follow_up_date)}</span>
                {visit.follow_up_notes && <p>{visit.follow_up_notes}</p>}
                <small>Patient-entered appointment record</small>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="dashboard-section" aria-labelledby="dashboard-recent-title">
        <div className="dashboard-section-heading">
          <h2 id="dashboard-recent-title">Recent timeline</h2>
          <button type="button" className="dashboard-text-button" onClick={() => onNavigate('timeline')}>View full timeline</button>
        </div>
        {timeline.length === 0 ? (
          <p className="dashboard-empty-note">Dated health records will appear here when available.</p>
        ) : (
          <ol className="dashboard-timeline">
            {timeline.slice(0, 3).map((item) => (
              <li key={item.id}>
                <span className="dashboard-timeline-date">{item.date ? formatRecordDate(item.date) : 'Date not recorded'}</span>
                <strong>{item.title}</strong>
                {item.details && <p>{item.details}</p>}
                <small><SourceLink item={item} /></small>
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  )
}
