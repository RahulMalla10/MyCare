import { api } from '../../shared/api'
import {
  buildHealthTimeline,
  buildRecordedTrends,
  formatFactValue,
  formatRecordDate,
  isLaboratoryFact,
  recordedMeasurements,
} from '../../shared/patientRecords'
import { usePatientRecords } from '../../shared/usePatientRecords'
import type { PatientRecordFact } from '../../shared/api'
import type { PortalSection } from '../dashboard/DashboardPage'
import './HealthTimelinePage.css'

type HealthTimelinePageProps = {
  onNavigate: (section: PortalSection) => void
}

function FactSource({ fact }: { fact: PatientRecordFact }) {
  return (
    <a
      href={api.documentFileUrl(fact.source.document_id)}
      target="_blank"
      rel="noreferrer"
    >
      {fact.source.document_title} · page {fact.source.page_no}
    </a>
  )
}

function FactCard({ fact }: { fact: PatientRecordFact }) {
  const date = fact.event_date
    ? `Event date · ${formatRecordDate(fact.event_date)}`
    : fact.source.document_date
      ? `Document date · ${formatRecordDate(fact.source.document_date)}; event date not recorded`
      : 'Event date not recorded'

  return (
    <li className="timeline-fact-card">
      <div>
        <h3>{fact.label}</h3>
        <p className="timeline-fact-value">{formatFactValue(fact)}</p>
        <p className="timeline-fact-date">{date}</p>
      </div>
      <p className="timeline-fact-snippet">{fact.snippet}</p>
      <p className="timeline-source">
        <FactSource fact={fact} />
        <span>Reviewed document fact</span>
      </p>
    </li>
  )
}

export function HealthTimelinePage({ onNavigate }: HealthTimelinePageProps) {
  const { records, loading, error, retry } = usePatientRecords()

  if (loading) return <p className="timeline-status" role="status">Loading your health timeline…</p>
  if (error || !records) {
    return (
      <div className="timeline-error" role="alert">
        <p>{error || 'Your health timeline could not be loaded.'}</p>
        <button type="button" className="timeline-button" onClick={retry}>Retry</button>
      </div>
    )
  }

  const timeline = buildHealthTimeline(records)
  const labResults = records.facts.filter(isLaboratoryFact)
  const measurements = recordedMeasurements(records.facts)
  const trends = buildRecordedTrends(records.facts)
  const measurementTrendFactIds = new Set(trends.flatMap((trend) => trend.facts.map((fact) => fact.fact_id)))
  const singleMeasurements = measurements.filter((fact) => !measurementTrendFactIds.has(fact.fact_id))

  return (
    <div className="health-timeline-page">
      <header className="timeline-heading">
        <p className="timeline-eyebrow">Your records</p>
        <h1>Health timeline</h1>
        <p>Review dated facts and personal records with their source and date information. MyCare does not infer missing dates or interpret trends.</p>
        <button type="button" className="timeline-button" onClick={() => onNavigate('visit')}>Prepare visit sheet</button>
      </header>

      <section className="timeline-section" aria-labelledby="lab-results-title">
        <div className="timeline-section-heading">
          <h2 id="lab-results-title">Laboratory results</h2>
          <p>Only reviewed results are shown. Values and units are quoted from their records.</p>
        </div>
        {labResults.length === 0 ? (
          <p className="timeline-empty">No reviewed laboratory results were found in your records.</p>
        ) : (
          <ul className="timeline-fact-list">
            {labResults.map((fact) => <FactCard fact={fact} key={fact.fact_id} />)}
          </ul>
        )}
      </section>

      <section className="timeline-section" aria-labelledby="recorded-trends-title">
        <div className="timeline-section-heading">
          <h2 id="recorded-trends-title">Recorded trends</h2>
          <p>Repeated measurements are listed by date without calculating or judging a change.</p>
        </div>
        {trends.length === 0 && singleMeasurements.length === 0 ? (
          <p className="timeline-empty">No repeated or other reviewed measurements were found.</p>
        ) : (
          <>
            {trends.map((trend) => (
              <section className="timeline-trend" aria-label={trend.label} key={`${trend.label}-${trend.unit}`}>
                <h3>{trend.label}</h3>
                <ol>
                  {trend.facts.map((fact) => (
                    <li key={fact.fact_id}>
                      <div>
                        <strong>{formatFactValue(fact)}</strong>
                        <span>{fact.event_date
                          ? `Event date · ${formatRecordDate(fact.event_date)}`
                          : fact.source.document_date
                            ? `Document date · ${formatRecordDate(fact.source.document_date)}`
                            : 'Date not recorded'}</span>
                      </div>
                      <FactSource fact={fact} />
                    </li>
                  ))}
                </ol>
              </section>
            ))}
            {singleMeasurements.length > 0 && (
              <section className="timeline-single-measurements" aria-labelledby="single-measurements-title">
                <h3 id="single-measurements-title">Other recorded measurements</h3>
                <ul className="timeline-fact-list">
                  {singleMeasurements.map((fact) => <FactCard fact={fact} key={fact.fact_id} />)}
                </ul>
              </section>
            )}
          </>
        )}
      </section>

      <section className="timeline-section" aria-labelledby="appointments-title">
        <div className="timeline-section-heading">
          <h2 id="appointments-title">Appointments and follow-ups</h2>
          <p>These details were entered by you in My History.</p>
        </div>
        {records.doctor_visits.length === 0 ? (
          <p className="timeline-empty">No appointment records have been added.</p>
        ) : (
          <ul className="timeline-appointment-list">
            {records.doctor_visits.map((visit) => (
              <li key={visit.id}>
                <strong>{visit.institution_name}</strong>
                <span>{visit.doctor_name} · visit date {formatRecordDate(visit.visit_date)}</span>
                {visit.follow_up_needed && (
                  <p>
                    Follow-up planned
                    {visit.follow_up_date ? ` · ${formatRecordDate(visit.follow_up_date)}` : ''}
                    {visit.follow_up_notes ? ` · ${visit.follow_up_notes}` : ''}
                  </p>
                )}
                <small>Patient-entered appointment record</small>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="timeline-section" aria-labelledby="all-events-title">
        <div className="timeline-section-heading">
          <h2 id="all-events-title">All health events</h2>
          <p>Document facts and patient-entered history are kept distinguishable.</p>
        </div>
        {timeline.length === 0 ? (
          <p className="timeline-empty">No health events have been recorded yet.</p>
        ) : (
          <ol className="health-event-list">
            {timeline.map((item) => (
              <li key={item.id}>
                <span className="health-event-date">{item.dateDescription}</span>
                <h3>{item.title}</h3>
                {item.details && <p>{item.details}</p>}
                <small>
                  {item.documentId
                    ? <a href={api.documentFileUrl(item.documentId)} target="_blank" rel="noreferrer">{item.sourceLabel}</a>
                    : item.sourceLabel}
                </small>
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  )
}
