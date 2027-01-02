import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../../shared/api'
import { LoadingSkeleton } from '../../shared/LoadingSkeleton'
import { useConfirmation } from '../../shared/useConfirmation'
import type {
  Habits,
  HabitsUpdate,
  DoctorVisit,
  DoctorVisitInput,
  HistoryEntry,
  HistoryEntryInput,
  HistoryKind,
  PatientMedicine,
  PatientMedicineInput,
  PatientProfile,
  ProfileUpdate,
} from '../../shared/api'
import './MyHistoryPage.css'

type PageData = {
  profile: PatientProfile
  entries: HistoryEntry[]
  medicines: PatientMedicine[]
  habits: Habits
  doctorVisits: DoctorVisit[]
}

type MyHistoryPageProps = {
  onDirtyChange: (dirty: boolean) => void
}

const HISTORY_KIND_LABELS: Record<HistoryKind, string> = {
  illness: 'Illness or condition',
  allergy: 'Allergy',
  family_history: 'Family history',
  symptom: 'Symptom',
}

const HISTORY_KINDS: HistoryKind[] = ['illness', 'allergy', 'family_history', 'symptom']

function isHistoryKind(value: string): value is HistoryKind {
  return value === 'illness'
    || value === 'allergy'
    || value === 'family_history'
    || value === 'symptom'
}

function localToday(): string {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}

const TODAY = localToday()

function displayDate(value: string | null): string {
  if (!value) return 'Date not recorded'
  const [year, month, day] = value.split('-').map(Number)
  return new Date(year, month - 1, day).toLocaleDateString()
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback
}

function confirmSave(confirm: ReturnType<typeof useConfirmation>, action: string): Promise<boolean> {
  return confirm({
    title: 'Confirm save',
    message: `Would you like to ${action}?`,
    confirmLabel: 'Save',
  })
}

async function confirmDelete(confirm: ReturnType<typeof useConfirmation>, action: string): Promise<boolean> {
  if (!(await confirm({
    title: 'Delete record?',
    message: `Delete ${action}? It will no longer appear in your records.`,
    confirmLabel: 'Continue',
    tone: 'danger',
  }))) return false
  return confirm({
    title: 'Confirm deletion',
    message: `Are you sure you want to delete ${action}?`,
    confirmLabel: 'Delete',
    tone: 'danger',
  })
}

export function MyHistoryPage({ onDirtyChange }: MyHistoryPageProps) {
  const [data, setData] = useState<PageData | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [retry, setRetry] = useState(0)
  const [dirtyForms, setDirtyForms] = useState<Record<string, boolean>>({})
  const hasUnsavedChanges = Object.values(dirtyForms).some(Boolean)

  useEffect(() => {
    let active = true
    api.getProfile()
      .then(async (profile) => {
        const [entries, medicines, habits, doctorVisits] = await Promise.all([
          api.listHistory(),
          api.listPatientMedicines(),
          api.getHabits(),
          api.listDoctorVisits(),
        ])
        return { profile, entries, medicines, habits, doctorVisits }
      })
      .then((pageData) => {
        if (active) setData(pageData)
      })
      .catch((error: unknown) => {
        if (active) setLoadError(errorMessage(error, 'Your history could not be loaded.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [retry])

  useEffect(() => {
    onDirtyChange(hasUnsavedChanges)
  }, [hasUnsavedChanges, onDirtyChange])

  useEffect(() => {
    if (!hasUnsavedChanges) return
    function warnBeforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', warnBeforeUnload)
    return () => window.removeEventListener('beforeunload', warnBeforeUnload)
  }, [hasUnsavedChanges])

  function markDirty(form: string, dirty: boolean) {
    setDirtyForms((current) => {
      if (current[form] === dirty) return current
      return { ...current, [form]: dirty }
    })
  }

  function retryLoad() {
    setLoading(true)
    setLoadError('')
    setRetry((value) => value + 1)
  }

  if (loading) {
    return <LoadingSkeleton label="Loading your health history" variant="rows" />
  }

  if (loadError || !data) {
    return (
      <div className="history-notice history-error" role="alert">
        <p>{loadError || 'Your history could not be loaded.'}</p>
        <button type="button" className="history-secondary-button" onClick={retryLoad}>
          Retry
        </button>
      </div>
    )
  }

  return (
    <div className="history-page">
      <header className="history-heading">
        <p className="history-eyebrow">Your records</p>
        <h1>My history</h1>
        <p>Keep personal health information together. These details are entered by you, not confirmed by a clinician.</p>
      </header>

      <ProfileForm profile={data.profile} onDirtyChange={markDirty} />
      <HistorySection entries={data.entries} onDirtyChange={markDirty} />
      <PatientMedicinesSection medicines={data.medicines} onDirtyChange={markDirty} />
      <HabitsForm habits={data.habits} onDirtyChange={markDirty} />
      <DoctorVisitsSection visits={data.doctorVisits} onDirtyChange={markDirty} />
    </div>
  )
}

type DirtyCallback = (form: string, dirty: boolean) => void

type ProfileDraft = ProfileUpdate

function profileDraft(profile: PatientProfile): ProfileDraft {
  return {
    full_name: profile.full_name,
    date_of_birth: profile.date_of_birth,
    emergency_contact: profile.emergency_contact,
    version: profile.version,
  }
}

function ProfileForm({ profile, onDirtyChange }: { profile: PatientProfile; onDirtyChange: DirtyCallback }) {
  const confirm = useConfirmation()
  const [draft, setDraft] = useState(() => profileDraft(profile))
  const [savedProfile, setSavedProfile] = useState(profile)
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')
  const isDirty = JSON.stringify(draft) !== JSON.stringify(profileDraft(savedProfile))

  useEffect(() => onDirtyChange('profile', isDirty), [isDirty, onDirtyChange])

  function update<K extends keyof ProfileDraft>(field: K, value: ProfileDraft[K]) {
    setDraft((current) => ({ ...current, [field]: value }))
    setError('')
    setSaved('')
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!(await confirmSave(confirm, 'save your profile'))) return
    setSaving(true)
    setError('')
    setSaved('')
    try {
      const response = await api.updateProfile(draft)
      setDraft(profileDraft(response))
      setSavedProfile(response)
      setEditing(false)
      setSaved('Profile saved.')
    } catch (saveError) {
      setError(errorMessage(saveError, 'Your profile could not be saved.'))
    } finally {
      setSaving(false)
    }
  }

  function cancel() {
    setDraft(profileDraft(savedProfile))
    setEditing(false)
    setError('')
    setSaved('')
  }

  return (
    <section className="history-section" aria-labelledby="profile-title">
      <div className="history-section-heading">
        <div>
          <h2 id="profile-title">Personal profile</h2>
          <p>Optional details you choose to share.</p>
        </div>
        <SourceLabel />
      </div>
      <form className="history-form" onSubmit={submit}>
        <fieldset className="history-form-grid history-fieldset" disabled={!editing || saving}>
          <label className="history-field">
            Full name
            <input
              maxLength={160}
              value={draft.full_name ?? ''}
              onChange={(event) => update('full_name', event.currentTarget.value || null)}
            />
          </label>
          <label className="history-field">
            Date of birth
            <input
              type="date"
              max={TODAY}
              value={draft.date_of_birth ?? ''}
              onChange={(event) => update('date_of_birth', event.currentTarget.value || null)}
            />
          </label>
          <label className="history-field history-field-full">
            Emergency contact
            <input
              maxLength={255}
              value={draft.emergency_contact ?? ''}
              onChange={(event) => update('emergency_contact', event.currentTarget.value || null)}
            />
          </label>
        </fieldset>
        <FormFeedback error={error} saved={saved} />
        {editing ? (
          <FormActions saving={saving} dirty={isDirty} onCancel={cancel} />
        ) : (
          <button type="button" className="history-secondary-button history-edit-button" onClick={() => setEditing(true)}>Edit profile</button>
        )}
      </form>
    </section>
  )
}

type HistoryDraft = HistoryEntryInput

const EMPTY_HISTORY_DRAFT: HistoryDraft = {
  kind: 'illness',
  title: '',
  details: null,
  start_date: null,
  end_date: null,
}

function HistorySection({ entries: initialEntries, onDirtyChange }: { entries: HistoryEntry[]; onDirtyChange: DirtyCallback }) {
  const confirm = useConfirmation()
  const [entries, setEntries] = useState(initialEntries)
  const [draft, setDraft] = useState<HistoryDraft | null>(null)
  const [baseDraft, setBaseDraft] = useState<HistoryDraft | null>(null)
  const [editing, setEditing] = useState<HistoryEntry | null>(null)
  const [saving, setSaving] = useState(false)
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')
  const isDirty = draft !== null && baseDraft !== null && JSON.stringify(draft) !== JSON.stringify(baseDraft)

  useEffect(() => onDirtyChange('history', isDirty), [isDirty, onDirtyChange])

  function beginAdd() {
    const empty = { ...EMPTY_HISTORY_DRAFT }
    setDraft(empty)
    setBaseDraft(empty)
    setEditing(null)
    setError('')
    setSaved('')
  }

  function beginEdit(entry: HistoryEntry) {
    const values: HistoryDraft = {
      kind: entry.kind,
      title: entry.title,
      details: entry.details,
      start_date: entry.start_date,
      end_date: entry.end_date,
    }
    setDraft(values)
    setBaseDraft(values)
    setEditing(entry)
    setError('')
    setSaved('')
  }

  function cancel() {
    setDraft(null)
    setBaseDraft(null)
    setEditing(null)
    setError('')
    setSaved('')
  }

  function update<K extends keyof HistoryDraft>(field: K, value: HistoryDraft[K]) {
    setDraft((current) => current ? { ...current, [field]: value } : current)
    setError('')
    setSaved('')
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!draft) return
    if (!(await confirmSave(confirm, editing ? 'save these history changes' : 'add this history entry'))) return
    setSaving(true)
    setError('')
    setSaved('')
    const values: HistoryDraft = {
      ...draft,
      title: draft.title.trim(),
      details: draft.details?.trim() || null,
    }
    try {
      const result = editing
        ? await api.updateHistory(editing.id, { ...values, version: editing.version })
        : await api.createHistory(values)
      setEntries((current) => editing
        ? current.map((entry) => entry.id === result.id ? result : entry)
        : [result, ...current])
      setDraft(null)
      setBaseDraft(null)
      setEditing(null)
      setSaved(editing ? 'History entry updated.' : 'History entry saved.')
    } catch (saveError) {
      setError(errorMessage(saveError, 'This history entry could not be saved.'))
    } finally {
      setSaving(false)
    }
  }

  async function remove(entry: HistoryEntry) {
    if (!(await confirmDelete(confirm, 'this history entry'))) return
    setDeletingId(entry.id)
    setError('')
    setSaved('')
    try {
      await api.deleteHistory(entry.id, entry.version)
      setEntries((current) => current.filter((item) => item.id !== entry.id))
      setSaved('History entry deleted.')
    } catch (deleteError) {
      setError(errorMessage(deleteError, 'This history entry could not be deleted.'))
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <section className="history-section" aria-labelledby="health-history-title">
      <div className="history-section-heading">
        <div>
          <h2 id="health-history-title">Health history</h2>
          <p>Record illnesses, allergies, family history, or symptoms. Dates may be left blank if unknown.</p>
        </div>
        <SourceLabel />
      </div>
      {!draft && (
        <button type="button" className="history-primary-button history-add-button" onClick={beginAdd}>
          Add history entry
        </button>
      )}
      {draft && (
        <form className="history-form history-editor" onSubmit={submit}>
          <div className="history-form-grid">
            <label className="history-field">
              Type
              <select value={draft.kind} onChange={(event) => {
                const kind = event.currentTarget.value
                if (isHistoryKind(kind)) update('kind', kind)
              }}>
                {HISTORY_KINDS.map((kind) => (
                  <option key={kind} value={kind}>{HISTORY_KIND_LABELS[kind]}</option>
                ))}
              </select>
            </label>
            <label className="history-field">
              Title
              <input
                required
                maxLength={160}
                value={draft.title}
                onChange={(event) => update('title', event.currentTarget.value)}
              />
            </label>
            <label className="history-field history-field-full">
              Details
              <textarea
                maxLength={4000}
                rows={3}
                value={draft.details ?? ''}
                onChange={(event) => update('details', event.currentTarget.value || null)}
              />
            </label>
            <label className="history-field">
              Start date (optional)
              <input
                type="date"
                max={TODAY}
                value={draft.start_date ?? ''}
                onChange={(event) => update('start_date', event.currentTarget.value || null)}
              />
            </label>
            <label className="history-field">
              End date (optional)
              <input
                type="date"
                max={TODAY}
                value={draft.end_date ?? ''}
                onChange={(event) => update('end_date', event.currentTarget.value || null)}
              />
            </label>
          </div>
          <FormFeedback error={error} saved="" />
          <FormActions saving={saving} dirty={isDirty} showCancel onCancel={cancel} submitLabel={editing ? 'Save changes' : 'Save entry'} />
        </form>
      )}
      {!draft && <FormFeedback error={error} saved={saved} />}
      {!draft && entries.length === 0 && (
        <p className="history-empty">No health history has been added.</p>
      )}
      <ul className="history-record-list">
        {entries.map((entry) => (
          <li className="history-record" key={entry.id}>
            <div className="history-record-body">
              <p className="history-record-kind">{HISTORY_KIND_LABELS[entry.kind]}</p>
              <h3>{entry.title}</h3>
              {entry.details && <p>{entry.details}</p>}
              <p className="history-record-dates">
                {displayDate(entry.start_date)}
                {entry.end_date ? ` – ${displayDate(entry.end_date)}` : ''}
              </p>
              <SourceLabel />
            </div>
            <div className="history-record-actions">
              <button type="button" className="history-secondary-button history-edit-button" onClick={() => beginEdit(entry)}>Edit</button>
              <button
                type="button"
                className="history-text-button"
                disabled={deletingId === entry.id}
                onClick={() => void remove(entry)}
              >
                {deletingId === entry.id ? 'Deleting…' : 'Delete'}
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}

function PatientMedicinesSection({ medicines: initialMedicines, onDirtyChange }: { medicines: PatientMedicine[]; onDirtyChange: DirtyCallback }) {
  const confirm = useConfirmation()
  const [medicines, setMedicines] = useState(initialMedicines)
  const [draft, setDraft] = useState<PatientMedicineInput | null>(null)
  const [baseDraft, setBaseDraft] = useState<PatientMedicineInput | null>(null)
  const [editing, setEditing] = useState<PatientMedicine | null>(null)
  const [saving, setSaving] = useState(false)
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')
  const isDirty = draft !== null && baseDraft !== null && JSON.stringify(draft) !== JSON.stringify(baseDraft)

  useEffect(() => onDirtyChange('medicines', isDirty), [isDirty, onDirtyChange])

  function beginAdd() {
    const empty: PatientMedicineInput = { name: '', strength: null, frequency: null, still_taking: true }
    setDraft(empty)
    setBaseDraft(empty)
    setEditing(null)
    setError('')
    setSaved('')
  }

  function beginEdit(medicine: PatientMedicine) {
    const values: PatientMedicineInput = {
      name: medicine.name,
      strength: medicine.strength,
      frequency: medicine.frequency,
      still_taking: medicine.still_taking,
    }
    setDraft(values)
    setBaseDraft(values)
    setEditing(medicine)
    setError('')
    setSaved('')
  }

  function cancel() {
    setDraft(null)
    setBaseDraft(null)
    setEditing(null)
    setError('')
    setSaved('')
  }

  function update<K extends keyof PatientMedicineInput>(field: K, value: PatientMedicineInput[K]) {
    setDraft((current) => current ? { ...current, [field]: value } : current)
    setError('')
    setSaved('')
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!draft) return
    if (!(await confirmSave(confirm, editing ? 'save these medicine changes' : 'add this medicine'))) return
    setSaving(true)
    setError('')
    setSaved('')
    const values: PatientMedicineInput = {
      ...draft,
      name: draft.name.trim(),
      strength: draft.strength?.trim() || null,
      frequency: draft.frequency?.trim() || null,
    }
    try {
      const result = editing
        ? await api.updatePatientMedicine(editing.id, { ...values, version: editing.version })
        : await api.createPatientMedicine(values)
      setMedicines((current) => editing
        ? current.map((medicine) => medicine.id === result.id ? result : medicine)
        : [result, ...current])
      setDraft(null)
      setBaseDraft(null)
      setEditing(null)
      setSaved(editing ? 'Patient-reported medicine updated.' : 'Patient-reported medicine saved.')
    } catch (saveError) {
      setError(errorMessage(saveError, 'This medicine could not be saved.'))
    } finally {
      setSaving(false)
    }
  }

  async function remove(medicine: PatientMedicine) {
    if (!(await confirmDelete(confirm, 'this patient-reported medicine'))) return
    setDeletingId(medicine.id)
    setError('')
    setSaved('')
    try {
      await api.deletePatientMedicine(medicine.id, medicine.version)
      setMedicines((current) => current.filter((item) => item.id !== medicine.id))
      setSaved('Patient-reported medicine deleted.')
    } catch (deleteError) {
      setError(errorMessage(deleteError, 'This medicine could not be deleted.'))
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <section className="history-section" aria-labelledby="patient-medicines-title">
      <div className="history-section-heading">
        <div>
          <h2 id="patient-medicines-title">Medicines you report</h2>
          <p>This is your report, not a clinician-confirmed instruction. It does not change information from your documents.</p>
        </div>
        <SourceLabel />
      </div>
      {!draft && (
        <button type="button" className="history-primary-button history-add-button" onClick={beginAdd}>
          Add a medicine
        </button>
      )}
      {draft && (
        <form className="history-form history-editor" onSubmit={submit}>
          <div className="history-form-grid">
            <label className="history-field">
              Medicine name
              <input
                required
                maxLength={160}
                value={draft.name}
                onChange={(event) => update('name', event.currentTarget.value)}
              />
            </label>
            <label className="history-field">
              Strength (as you know it)
              <input
                maxLength={120}
                value={draft.strength ?? ''}
                onChange={(event) => update('strength', event.currentTarget.value || null)}
              />
            </label>
            <label className="history-field history-field-full">
              Frequency (as you report it)
              <input
                maxLength={255}
                value={draft.frequency ?? ''}
                onChange={(event) => update('frequency', event.currentTarget.value || null)}
              />
            </label>
            <label className="history-checkbox-field">
              <input
                type="checkbox"
                checked={draft.still_taking}
                onChange={(event) => update('still_taking', event.currentTarget.checked)}
              />
              I currently report taking this medicine
            </label>
          </div>
          <FormFeedback error={error} saved="" />
          <FormActions saving={saving} dirty={isDirty} showCancel onCancel={cancel} submitLabel={editing ? 'Save changes' : 'Save medicine'} />
        </form>
      )}
      {!draft && <FormFeedback error={error} saved={saved} />}
      {!draft && medicines.length === 0 && (
        <p className="history-empty">No patient-reported medicines have been added.</p>
      )}
      <ul className="history-record-list">
        {medicines.map((medicine) => (
          <li className="history-record" key={medicine.id}>
            <div className="history-record-body">
              <h3>{medicine.name}</h3>
              {medicine.strength && <p>Strength: {medicine.strength}</p>}
              {medicine.frequency && <p>Frequency reported: {medicine.frequency}</p>}
              <p>{medicine.still_taking ? 'Currently reported as taking' : 'Not currently reported as taking'}</p>
              <SourceLabel />
            </div>
            <div className="history-record-actions">
              <button type="button" className="history-secondary-button history-edit-button" onClick={() => beginEdit(medicine)}>Edit</button>
              <button
                type="button"
                className="history-text-button"
                disabled={deletingId === medicine.id}
                onClick={() => void remove(medicine)}
              >
                {deletingId === medicine.id ? 'Deleting…' : 'Delete'}
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}

type DoctorVisitDraft = DoctorVisitInput

const EMPTY_VISIT_DRAFT: DoctorVisitDraft = {
  institution_name: '',
  doctor_name: '',
  visit_date: '',
  follow_up_needed: false,
  follow_up_date: null,
  follow_up_notes: null,
}

function doctorVisitDraft(visit: DoctorVisit): DoctorVisitDraft {
  return {
    institution_name: visit.institution_name,
    doctor_name: visit.doctor_name,
    visit_date: visit.visit_date,
    follow_up_needed: visit.follow_up_needed,
    follow_up_date: visit.follow_up_date,
    follow_up_notes: visit.follow_up_notes,
  }
}

function DoctorVisitsSection({ visits: initialVisits, onDirtyChange }: { visits: DoctorVisit[]; onDirtyChange: DirtyCallback }) {
  const confirm = useConfirmation()
  const [visits, setVisits] = useState(initialVisits)
  const [draft, setDraft] = useState<DoctorVisitDraft | null>(null)
  const [baseDraft, setBaseDraft] = useState<DoctorVisitDraft | null>(null)
  const [editing, setEditing] = useState<DoctorVisit | null>(null)
  const [saving, setSaving] = useState(false)
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')
  const isDirty = draft !== null && baseDraft !== null && JSON.stringify(draft) !== JSON.stringify(baseDraft)

  useEffect(() => onDirtyChange('doctor-visits', isDirty), [isDirty, onDirtyChange])

  function beginAdd() {
    const empty = { ...EMPTY_VISIT_DRAFT }
    setDraft(empty)
    setBaseDraft(empty)
    setEditing(null)
    setError('')
    setSaved('')
  }

  function beginEdit(visit: DoctorVisit) {
    const values = doctorVisitDraft(visit)
    setDraft(values)
    setBaseDraft(values)
    setEditing(visit)
    setError('')
    setSaved('')
  }

  function cancel() {
    setDraft(null)
    setBaseDraft(null)
    setEditing(null)
    setError('')
    setSaved('')
  }

  function update<K extends keyof DoctorVisitDraft>(field: K, value: DoctorVisitDraft[K]) {
    setDraft((current) => {
      if (!current) return current
      const next = { ...current, [field]: value }
      if (field === 'follow_up_needed' && value === false) {
        next.follow_up_date = null
        next.follow_up_notes = null
      }
      return next
    })
    setError('')
    setSaved('')
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!draft) return
    if (!(await confirmSave(confirm, editing ? 'save these visit changes' : 'add this doctor visit'))) return
    setSaving(true)
    setError('')
    setSaved('')
    const values: DoctorVisitDraft = {
      ...draft,
      institution_name: draft.institution_name.trim(),
      doctor_name: draft.doctor_name.trim(),
      follow_up_notes: draft.follow_up_notes?.trim() || null,
    }
    try {
      const result = editing
        ? await api.updateDoctorVisit(editing.id, { ...values, version: editing.version })
        : await api.createDoctorVisit(values)
      setVisits((current) => editing
        ? current.map((visit) => visit.id === result.id ? result : visit)
        : [result, ...current])
      setDraft(null)
      setBaseDraft(null)
      setEditing(null)
      setSaved(editing ? 'Doctor visit updated.' : 'Doctor visit saved.')
    } catch (saveError) {
      setError(errorMessage(saveError, 'This doctor visit could not be saved.'))
    } finally {
      setSaving(false)
    }
  }

  async function remove(visit: DoctorVisit) {
    if (!(await confirmDelete(confirm, 'this doctor visit'))) return
    setDeletingId(visit.id)
    setError('')
    setSaved('')
    try {
      await api.deleteDoctorVisit(visit.id, visit.version)
      setVisits((current) => current.filter((item) => item.id !== visit.id))
      setSaved('Doctor visit deleted.')
    } catch (deleteError) {
      setError(errorMessage(deleteError, 'This doctor visit could not be deleted.'))
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <section className="history-section" aria-labelledby="doctor-visits-title">
      <div className="history-section-heading">
        <div>
          <h2 id="doctor-visits-title">Doctor visits</h2>
          <p>Keep a record of appointments and any planned follow-up.</p>
        </div>
        <SourceLabel />
      </div>
      {!draft && (
        <button type="button" className="history-primary-button history-add-button" onClick={beginAdd}>
          Add doctor visit
        </button>
      )}
      {draft && (
        <form className="history-form history-editor" onSubmit={submit}>
          <div className="history-form-grid">
            <label className="history-field">
              Institution or clinic
              <input required maxLength={200} value={draft.institution_name} onChange={(event) => update('institution_name', event.currentTarget.value)} />
            </label>
            <label className="history-field">
              Doctor name
              <input required maxLength={160} value={draft.doctor_name} onChange={(event) => update('doctor_name', event.currentTarget.value)} />
            </label>
            <label className="history-field">
              Visit date
              <input required type="date" max={TODAY} value={draft.visit_date} onChange={(event) => update('visit_date', event.currentTarget.value)} />
            </label>
            <label className="history-checkbox-field">
              <input type="checkbox" checked={draft.follow_up_needed} onChange={(event) => update('follow_up_needed', event.currentTarget.checked)} />
              Follow-up planned
            </label>
            {draft.follow_up_needed && (
              <>
                <label className="history-field">
                  Follow-up date (optional)
                  <input type="date" min={draft.visit_date || undefined} value={draft.follow_up_date ?? ''} onChange={(event) => update('follow_up_date', event.currentTarget.value || null)} />
                </label>
                <label className="history-field history-field-full">
                  Follow-up notes (optional)
                  <textarea rows={2} maxLength={2000} value={draft.follow_up_notes ?? ''} onChange={(event) => update('follow_up_notes', event.currentTarget.value || null)} />
                </label>
              </>
            )}
          </div>
          <FormFeedback error={error} saved="" />
          <FormActions saving={saving} dirty={isDirty} showCancel onCancel={cancel} submitLabel={editing ? 'Save changes' : 'Save visit'} />
        </form>
      )}
      {!draft && <FormFeedback error={error} saved={saved} />}
      {!draft && visits.length === 0 && <p className="history-empty">No doctor visits have been added.</p>}
      <ul className="history-record-list">
        {visits.map((visit) => (
          <li className="history-record" key={visit.id}>
            <div className="history-record-body">
              <h3>{visit.institution_name}</h3>
              <p>{visit.doctor_name} · {displayDate(visit.visit_date)}</p>
              {visit.follow_up_needed && (
                <p>
                  Follow-up planned
                  {visit.follow_up_date ? ` · ${displayDate(visit.follow_up_date)}` : ''}
                  {visit.follow_up_notes ? ` · ${visit.follow_up_notes}` : ''}
                </p>
              )}
              <SourceLabel />
            </div>
            <div className="history-record-actions">
              <button type="button" className="history-secondary-button history-edit-button" onClick={() => beginEdit(visit)}>Edit</button>
              <button type="button" className="history-text-button" disabled={deletingId === visit.id} onClick={() => void remove(visit)}>
                {deletingId === visit.id ? 'Deleting…' : 'Delete'}
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}

function habitsDraft(habits: Habits): HabitsUpdate {
  return {
    activity: habits.activity,
    tobacco: habits.tobacco,
    alcohol: habits.alcohol,
    notes: habits.notes,
    version: habits.version,
  }
}

function HabitsForm({ habits, onDirtyChange }: { habits: Habits; onDirtyChange: DirtyCallback }) {
  const confirm = useConfirmation()
  const [draft, setDraft] = useState<HabitsUpdate>(() => habitsDraft(habits))
  const [savedHabits, setSavedHabits] = useState(habits)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')
  const isDirty = JSON.stringify(draft) !== JSON.stringify(habitsDraft(savedHabits))

  useEffect(() => onDirtyChange('habits', isDirty), [isDirty, onDirtyChange])

  function update<K extends keyof HabitsUpdate>(field: K, value: HabitsUpdate[K]) {
    setDraft((current) => ({ ...current, [field]: value }))
    setError('')
    setSaved('')
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!(await confirmSave(confirm, 'save your lifestyle information'))) return
    setSaving(true)
    setError('')
    setSaved('')
    try {
      const response = await api.updateHabits(draft)
      setDraft(habitsDraft(response))
      setSavedHabits(response)
      setSaved('Lifestyle information saved.')
    } catch (saveError) {
      setError(errorMessage(saveError, 'Lifestyle information could not be saved.'))
    } finally {
      setSaving(false)
    }
  }

  function cancel() {
    setDraft(habitsDraft(savedHabits))
    setError('')
    setSaved('')
  }

  return (
    <section className="history-section" aria-labelledby="habits-title">
      <div className="history-section-heading">
        <div>
          <h2 id="habits-title">Lifestyle information</h2>
          <p>Add only what you are comfortable recording.</p>
        </div>
        <SourceLabel />
      </div>
      <form className="history-form" onSubmit={submit}>
        <label className="history-field">
          Activity
          <textarea rows={2} maxLength={1000} value={draft.activity ?? ''} onChange={(event) => update('activity', event.currentTarget.value || null)} />
        </label>
        <label className="history-field">
          Tobacco
          <textarea rows={2} maxLength={1000} value={draft.tobacco ?? ''} onChange={(event) => update('tobacco', event.currentTarget.value || null)} />
        </label>
        <label className="history-field">
          Alcohol (if applicable)
          <span className="history-field-help">Include amount and frequency, such as drinks per day or week. Enter “none” if you do not drink.</span>
          <textarea rows={2} maxLength={1000} value={draft.alcohol ?? ''} onChange={(event) => update('alcohol', event.currentTarget.value || null)} />
        </label>
        <label className="history-field">
          Other notes
          <textarea rows={3} maxLength={10000} value={draft.notes ?? ''} onChange={(event) => update('notes', event.currentTarget.value || null)} />
        </label>
        <FormFeedback error={error} saved={saved} />
        <FormActions saving={saving} dirty={isDirty} onCancel={cancel} />
      </form>
    </section>
  )
}

function SourceLabel() {
  return <span className="history-source-label">You entered this</span>
}

function FormFeedback({ error, saved }: { error: string; saved: string }) {
  return (
    <>
      {error && <p className="history-form-error" role="alert">{error}</p>}
      {saved && <p className="history-form-saved" role="status">{saved}</p>}
    </>
  )
}

function FormActions({
  saving,
  dirty,
  onCancel,
  submitLabel = 'Save changes',
  showCancel = false,
}: {
  saving: boolean
  dirty: boolean
  onCancel: () => void
  submitLabel?: string
  showCancel?: boolean
}) {
  return (
    <div className="history-form-actions">
      <button type="submit" className="history-primary-button" disabled={saving}>
        {saving ? 'Saving…' : submitLabel}
      </button>
      {(dirty || showCancel) && (
        <button type="button" className="history-secondary-button" disabled={saving} onClick={onCancel}>
          Cancel
        </button>
      )}
    </div>
  )
}
