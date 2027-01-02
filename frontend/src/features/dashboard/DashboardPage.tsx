import { api } from '../../shared/api'
import type { PatientRecordFact } from '../../shared/api'
import { LoadingSkeleton } from '../../shared/LoadingSkeleton'
import { CalendarPage } from '../calendar/CalendarPage'
import {
  buildHealthTimeline,
  buildRecordedTrends,
  deduplicateHealthFacts,
  factSources,
  formatFactValue,
  formatRecordDate,
  isLaboratoryFact,
  recordedMeasurements,
  upcomingVisits,
} from '../../shared/patientRecords'
import { usePatientRecords } from '../../shared/usePatientRecords'
import type { TimelineItem } from '../../shared/patientRecords'
import './DashboardPage.css'

export type PortalSection = 'documents' | 'history' | 'medicines' | 'assistant' | 'timeline' | 'visit' | 'calendar'

type DashboardLink = {
  section: Exclude<PortalSection, 'calendar'>
  title: string
  description: string
  action: string
  icon: string
}

const DASHBOARD_LINKS: DashboardLink[] = [
  { section: 'documents', title: 'My documents', description: 'Upload and review files.', action: 'Open documents', icon: 'M6 3h8l4 4v14H6z M14 3v5h5 M9 12h6 M9 16h6' },
  { section: 'history', title: 'My history', description: 'Manage your health details.', action: 'Open history', icon: 'M3 12a9 9 0 1 0 2.64-6.36L3 8 M3 3v5h5 M12 7v5l3 2' },
  { section: 'medicines', title: 'My medicines', description: 'Review medicine records.', action: 'Open medicines', icon: 'M5.5 18.5a4 4 0 0 1 0-5.66l7.34-7.34a4 4 0 0 1 5.66 5.66l-7.34 7.34a4 4 0 0 1-5.66 0Z M9 10l5 5' },
  { section: 'timeline', title: 'Health timeline', description: 'See results and changes over time.', action: 'Open timeline', icon: 'M4 19h16 M6 16l4-4 3 2 5-7' },
  { section: 'visit', title: 'Visit sheet', description: 'Prepare a summary for a visit.', action: 'Prepare visit sheet', icon: 'M6 3h12v18H6z M9 8h6 M9 12h6 M9 16h4' },
  { section: 'assistant', title: 'Ask MyCare', description: 'Ask questions with source links.', action: 'Ask a question', icon: 'M4 5h16v12H8l-4 4z M8 9h8 M8 13h6' },
]

function DashboardIcon({ path }: { path: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d={path} />
    </svg>
  )
}

type DashboardPageProps = {
  onNavigate: (section: PortalSection) => void
  onDirtyChange?: (dirty: boolean) => void
  alarmSoundEnabled?: boolean
  alarmSoundError?: string
  onAlarmSoundChange?: (enabled: boolean) => Promise<void>
}

function SourceLink({ item }: { item: TimelineItem }) {
  if (item.sources?.length) {
    return (
      <span className="dashboard-source-list">
        {item.sources.map((source) => (
          <a
            href={api.documentFileUrl(source.document_id)}
            target="_blank"
            rel="noreferrer"
            key={`${source.document_id}-${source.page_no}`}
          >
            {source.document_title} · page {source.page_no}
          </a>
        ))}
      </span>
    )
  }
  if (!item.documentId) return <span>{item.sourceLabel}</span>
  return (
    <a href={api.documentFileUrl(item.documentId)} target="_blank" rel="noreferrer">
      {item.sourceLabel}
    </a>
  )
}

function MeasurementSource({ fact }: { fact: PatientRecordFact }) {
  return (
    <span className="dashboard-source-list">
      {factSources(fact).map((source) => (
        <a
          href={api.documentFileUrl(source.document_id)}
          target="_blank"
          rel="noreferrer"
          key={`${source.document_id}-${source.page_no}`}
        >
          {source.document_title} · page {source.page_no}
        </a>
      ))}
    </span>
  )
}

function measurementDate(fact: PatientRecordFact): string {
  if (fact.event_date) return `Event date · ${formatRecordDate(fact.event_date)}`
  if (fact.source.document_date) {
    return `Document date · ${formatRecordDate(fact.source.document_date)} · event date not recorded`
  }
  return 'Date not recorded'
}

function DashboardHeading() {
  return (
    <header className="dashboard-heading">
      <p className="dashboard-eyebrow">Welcome to MyCare</p>
      <h1>Your health, in one place.</h1>
      <p>Your documents, history, results, and next steps.</p>
    </header>
  )
}

function DashboardRecords({ onNavigate }: Pick<DashboardPageProps, 'onNavigate'>) {
  const { records, loading, error, retry } = usePatientRecords()

  if (loading) return <LoadingSkeleton label="Loading your health dashboard" variant="dashboard" />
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
  const canonicalFacts = deduplicateHealthFacts(records.facts)
  const trends = buildRecordedTrends(canonicalFacts)
  const repeatedMeasurementIds = new Set(trends.flatMap((trend) => trend.facts.map((fact) => fact.fact_id)))
  const latestRepeatedMeasurementIds = new Set(
    trends.map((trend) => trend.facts[trend.facts.length - 1].fact_id),
  )
  const measurementIds = new Set(recordedMeasurements(canonicalFacts).map((fact) => fact.fact_id))
  const recentMeasurements = canonicalFacts
    .filter((fact) => fact.review_status === 'reviewed'
      && (isLaboratoryFact(fact) || measurementIds.has(fact.fact_id))
      && (!repeatedMeasurementIds.has(fact.fact_id) || latestRepeatedMeasurementIds.has(fact.fact_id)))
    .sort((left, right) => {
      const leftDate = left.event_date ?? left.source.document_date ?? ''
      const rightDate = right.event_date ?? right.source.document_date ?? ''
      return rightDate.localeCompare(leftDate) || right.fact_id.localeCompare(left.fact_id)
    })
    .slice(0, 4)
  const reportedMedicines = records.patient_medicines.filter((medicine) => medicine.still_taking).length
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
    <>
      {isEmpty && (
        <section className="dashboard-empty" aria-labelledby="dashboard-empty-title">
          <h2 id="dashboard-empty-title">Your records are empty</h2>
          <p>Add a document or enter information in My History when you’re ready. MyCare will not fill in missing health details.</p>
          <button type="button" className="dashboard-button" onClick={() => onNavigate('documents')}>Add a document</button>
        </section>
      )}

      <section className="dashboard-stats" aria-label="Your record counts">
        <div><strong>{records.document_count}</strong><span>{records.document_count === 1 ? 'document' : 'documents'}</span></div>
        <div><strong>{records.history_entries.length}</strong><span>{records.history_entries.length === 1 ? 'history entry' : 'history entries'}</span></div>
        <div>
          <strong>{reportedMedicines}</strong>
          <span>{reportedMedicines === 1 ? 'reported medicine' : 'reported medicines'}</span>
          <small>marked as taking by you</small>
        </div>
        <div><strong>{records.facts.length}</strong><span>{records.facts.length === 1 ? 'reviewed fact' : 'reviewed facts'}</span></div>
      </section>

      <section className="dashboard-section" aria-labelledby="dashboard-measurements-title">
        <div className="dashboard-section-heading">
          <h2 id="dashboard-measurements-title">Latest recorded measurements</h2>
          <button type="button" className="dashboard-text-button" onClick={() => onNavigate('timeline')}>View all results</button>
        </div>
        {recentMeasurements.length === 0 ? (
          <p className="dashboard-empty-note">No reviewed laboratory results or measurements have been recorded.</p>
        ) : (
          <ul className="dashboard-measurements">
            {recentMeasurements.map((fact) => (
              <li className="dashboard-measurement" key={fact.fact_id}>
                <span className="dashboard-measurement-label">{fact.label}</span>
                <strong>{formatFactValue(fact)}</strong>
                <span className="dashboard-measurement-date">{measurementDate(fact)}</span>
                <small><MeasurementSource fact={fact} /></small>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="dashboard-section" aria-labelledby="dashboard-links-title">
        <div className="dashboard-section-heading">
          <h2 id="dashboard-links-title">Your records</h2>
        </div>
        <div className="dashboard-cards">
          {DASHBOARD_LINKS.map((link) => (
            <button
              type="button"
              className="dashboard-card"
              data-section={link.section}
              onClick={() => onNavigate(link.section)}
              key={link.section}
            >
              <span className="dashboard-card-icon"><DashboardIcon path={link.icon} /></span>
              <strong>{link.title}</strong>
              <span>{link.description}</span>
              <span className="dashboard-card-link">{link.action}<span aria-hidden="true"> →</span></span>
            </button>
          ))}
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
    </>
  )
}

export function DashboardPage({
  onNavigate,
  onDirtyChange,
  alarmSoundEnabled,
  alarmSoundError,
  onAlarmSoundChange,
}: DashboardPageProps) {
  return (
    <div className="dashboard-page">
      <DashboardHeading />
      <aside className="dashboard-calendar" aria-labelledby="dashboard-calendar-title">
        <h2 id="dashboard-calendar-title" className="dashboard-calendar-heading">Calendar</h2>
        <CalendarPage
          onDirtyChange={onDirtyChange}
          onExpand={() => onNavigate('calendar')}
          alarmSoundEnabled={alarmSoundEnabled}
          alarmSoundError={alarmSoundError}
          onAlarmSoundChange={onAlarmSoundChange}
        />
      </aside>
      <div className="dashboard-records">
        <DashboardRecords onNavigate={onNavigate} />
      </div>
    </div>
  )
}
