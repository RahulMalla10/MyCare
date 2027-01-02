import { api } from '../../shared/api'
import { LoadingSkeleton } from '../../shared/LoadingSkeleton'
import {
  formatFactValue,
  formatRecordDate,
  isLaboratoryFact,
  upcomingVisits,
} from '../../shared/patientRecords'
import { usePatientRecords } from '../../shared/usePatientRecords'
import type { PatientRecordFact } from '../../shared/api'
import type { PortalSection } from '../dashboard/DashboardPage'
import './PatientVisitSheetPage.css'

type PatientVisitSheetPageProps = {
  onNavigate: (section: PortalSection) => void
}

function sourceDate(fact: PatientRecordFact): string {
  if (fact.event_date) return `Event date · ${formatRecordDate(fact.event_date)}`
  if (fact.source.document_date) {
    return `Document date · ${formatRecordDate(fact.source.document_date)}; event date not recorded`
  }
  return 'Date not recorded'
}

function FactSource({ fact }: { fact: PatientRecordFact }) {
  return (
    <a href={api.documentFileUrl(fact.source.document_id)} target="_blank" rel="noreferrer">
      {fact.source.document_title} · page {fact.source.page_no}
    </a>
  )
}

function FactList({ facts }: { facts: PatientRecordFact[] }) {
  return (
    <ul className="visit-fact-list">
      {facts.map((fact) => (
        <li key={fact.fact_id}>
          <strong>{fact.label}: {formatFactValue(fact)}</strong>
          <span>{sourceDate(fact)}</span>
          <small><FactSource fact={fact} /> · reviewed document fact</small>
          <p>{fact.snippet}</p>
        </li>
      ))}
    </ul>
  )
}

export function PatientVisitSheetPage({ onNavigate }: PatientVisitSheetPageProps) {
  const { records, loading, error, retry } = usePatientRecords()

  if (loading) return <LoadingSkeleton label="Preparing your visit sheet" variant="cards" />
  if (error || !records) {
    return (
      <div className="visit-sheet-error" role="alert">
        <p>{error || 'Your visit sheet could not be loaded.'}</p>
        <button type="button" className="visit-sheet-button" onClick={retry}>Retry</button>
      </div>
    )
  }

  const allergies = records.facts.filter((fact) => fact.category.toLocaleLowerCase() === 'allergy')
  const conditions = records.facts.filter((fact) => ['diagnosis', 'condition'].includes(fact.category.toLocaleLowerCase()))
  const labResults = records.facts.filter(isLaboratoryFact)
  const datedMedicineRecords = records.facts.filter((fact) => fact.category.toLocaleLowerCase() === 'medicine')
  const upcomingAppointments = upcomingVisits(records.doctor_visits)
  const hasProfileDetails = Boolean(
    records.profile?.full_name
    || records.profile?.date_of_birth
    || records.profile?.birth_year
    || records.profile?.emergency_contact,
  )
  const hasRecords = Boolean(
    hasProfileDetails
    || records.history_entries.length
    || records.patient_medicines.length
    || records.doctor_visits.length
    || records.facts.length,
  )

  return (
    <article className="visit-sheet">
      <header className="visit-sheet-header">
        <p className="visit-sheet-eyebrow">For your next healthcare conversation</p>
        <h1>Your visit sheet</h1>
        <p>Prepared from your saved profile, reviewed document facts, and patient-entered records. Check dates and sources with your care team.</p>
        <div className="visit-sheet-actions">
          <button type="button" className="visit-sheet-button" onClick={() => window.print()}>Print visit sheet</button>
          <button type="button" className="visit-sheet-secondary" onClick={() => onNavigate('timeline')}>View health timeline</button>
        </div>
      </header>

      {!hasRecords && (
        <section className="visit-sheet-empty" aria-label="No saved records">
          <h2>No health details are saved yet</h2>
          <p>Add information in My History or upload a document before preparing a visit sheet.</p>
        </section>
      )}

      {records.profile && hasProfileDetails && (
        <section className="visit-sheet-section" aria-labelledby="visit-profile-title">
          <h2 id="visit-profile-title">Personal details</h2>
          {records.profile.full_name && <p><strong>Name:</strong> {records.profile.full_name}</p>}
          {records.profile.date_of_birth && <p><strong>Date of birth:</strong> {formatRecordDate(records.profile.date_of_birth)}</p>}
          {!records.profile.date_of_birth && records.profile.birth_year && (
            <p><strong>Birth year:</strong> {records.profile.birth_year}</p>
          )}
          {records.profile.emergency_contact && <p><strong>Emergency contact:</strong> {records.profile.emergency_contact}</p>}
          <small>Patient-entered profile details</small>
        </section>
      )}

      <section className="visit-sheet-section" aria-labelledby="visit-appointments-title">
        <h2 id="visit-appointments-title">Upcoming follow-ups</h2>
        {upcomingAppointments.length === 0 ? (
          <p>No upcoming follow-ups have been recorded.</p>
        ) : (
          <ul className="visit-sheet-list">
            {upcomingAppointments.map((visit) => (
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

      <section className="visit-sheet-section" aria-labelledby="visit-allergies-title">
        <h2 id="visit-allergies-title">Allergies in reviewed documents</h2>
        {allergies.length === 0 ? (
          <p>No reviewed allergy facts were found in documents.</p>
        ) : (
          <FactList facts={allergies} />
        )}
        <h3>Patient-entered allergies</h3>
        {records.history_entries.filter((entry) => entry.kind === 'allergy').length === 0 ? (
          <p>No patient-entered allergies have been recorded.</p>
        ) : (
          <ul className="visit-sheet-list">
            {records.history_entries.filter((entry) => entry.kind === 'allergy').map((entry) => (
              <li key={entry.id}>
                <strong>{entry.title}</strong>
                {entry.details && <p>{entry.details}</p>}
                <small>Patient-entered · not clinician-verified</small>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="visit-sheet-section" aria-labelledby="visit-conditions-title">
        <h2 id="visit-conditions-title">Documented diagnoses and conditions</h2>
        {conditions.length === 0 ? (
          <p>No reviewed diagnosis or condition facts were found in documents.</p>
        ) : (
          <FactList facts={conditions} />
        )}
        <h3>Patient-entered health history</h3>
        {records.history_entries.filter((entry) => entry.kind !== 'allergy').length === 0 ? (
          <p>No patient-entered health history has been recorded.</p>
        ) : (
          <ul className="visit-sheet-list">
            {records.history_entries.filter((entry) => entry.kind !== 'allergy').map((entry) => (
              <li key={entry.id}>
                <strong>{entry.title}</strong>
                {entry.details && <p>{entry.details}</p>}
                {(entry.start_date || entry.end_date) && (
                  <span>
                    {entry.start_date ? `From ${formatRecordDate(entry.start_date)}` : ''}
                    {entry.start_date && entry.end_date ? ' · ' : ''}
                    {entry.end_date ? `To ${formatRecordDate(entry.end_date)}` : ''}
                  </span>
                )}
                <small>Patient-entered · not clinician-verified</small>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="visit-sheet-section" aria-labelledby="visit-medicines-title">
        <h2 id="visit-medicines-title">Patient-reported medicines</h2>
        <p>These entries describe what you reported; they are not clinician-verified or a confirmed current regimen.</p>
        {records.patient_medicines.length === 0 ? (
          <p>No patient-reported medicines have been recorded.</p>
        ) : (
          <ul className="visit-sheet-list">
            {records.patient_medicines.map((medicine) => (
              <li key={medicine.id}>
                <strong>{medicine.name}</strong>
                {medicine.strength && <span>Strength as reported: {medicine.strength}</span>}
                {medicine.frequency && <span>Frequency as reported: {medicine.frequency}</span>}
                <small>
                  {medicine.still_taking ? 'Reported as taking' : 'Reported as not taking'} · patient-reported · not clinician-verified
                </small>
              </li>
            ))}
          </ul>
        )}
        {datedMedicineRecords.length > 0 && (
          <>
            <h3>Dated medicine records</h3>
            <p className="visit-sheet-caution">Dated medicine record · not confirmation of what to take now. Ask your care team to verify your current medicines.</p>
            <FactList facts={datedMedicineRecords} />
          </>
        )}
      </section>

      <section className="visit-sheet-section" aria-labelledby="visit-labs-title">
        <h2 id="visit-labs-title">Laboratory results</h2>
        {labResults.length === 0 ? (
          <p>No reviewed laboratory results were found in documents.</p>
        ) : (
          <FactList facts={labResults} />
        )}
      </section>

      <section className="visit-sheet-section" aria-labelledby="visit-visits-title">
        <h2 id="visit-visits-title">Visit records</h2>
        {records.doctor_visits.length === 0 ? (
          <p>No patient-entered doctor visits have been recorded.</p>
        ) : (
          <ul className="visit-sheet-list">
            {records.doctor_visits.map((visit) => (
              <li key={visit.id}>
                <strong>{visit.institution_name} · {visit.doctor_name}</strong>
                <span>Visit date: {formatRecordDate(visit.visit_date)}</span>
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
    </article>
  )
}
