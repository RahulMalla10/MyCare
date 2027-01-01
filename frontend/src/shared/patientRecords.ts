import type {
  DoctorVisit,
  HistoryEntry,
  PatientRecordFact,
  PatientRecords,
} from './api'

export type TimelineItem = {
  id: string
  date: string | null
  dateDescription: string
  title: string
  details: string
  sourceLabel: string
  documentId?: number
  pageNo?: number
}

type Trend = {
  label: string
  unit: string
  facts: PatientRecordFact[]
}

const METRIC_LABELS: Array<[RegExp, string]> = [
  [/\bblood pressure\b/i, 'Blood pressure'],
  [/\bhba1c\b/i, 'HbA1c'],
  [/\bfasting glucose\b/i, 'Fasting glucose'],
  [/\bglucose\b/i, 'Glucose'],
  [/\btotal cholesterol\b/i, 'Total cholesterol'],
  [/\bldl(?: cholesterol)?\b/i, 'LDL cholesterol'],
  [/\bhdl(?: cholesterol)?\b/i, 'HDL cholesterol'],
  [/\btriglycerides?\b/i, 'Triglycerides'],
  [/\bcreatinine\b/i, 'Creatinine'],
  [/\begfr\b/i, 'eGFR'],
  [/\bweight\b/i, 'Weight'],
  [/\bheight\b/i, 'Height'],
  [/\bbmi\b/i, 'BMI'],
  [/\b(?:haemoglobin|hemoglobin)\b/i, 'Haemoglobin'],
]

export function localDateString(date = new Date()): string {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

export function formatRecordDate(value: string | null): string {
  if (!value) return 'Date not recorded'
  const [year, month, day] = value.split('-').map(Number)
  if (!year || !month || !day) return 'Date not recorded'
  return new Date(year, month - 1, day).toLocaleDateString()
}

export function formatFactValue(fact: PatientRecordFact): string {
  if (!fact.unit || fact.value.toLocaleLowerCase().includes(fact.unit.toLocaleLowerCase())) {
    return fact.value
  }
  return fact.unit === '%' ? `${fact.value}%` : `${fact.value} ${fact.unit}`
}

function historyTitle(entry: HistoryEntry): string {
  const kind = entry.kind.replaceAll('_', ' ')
  return `${kind.charAt(0).toLocaleUpperCase()}${kind.slice(1)}: ${entry.title}`
}

export function buildHealthTimeline(records: PatientRecords): TimelineItem[] {
  const factItems = records.facts.map((fact): TimelineItem => {
    const eventDate = fact.event_date ?? fact.source.document_date
    const dateDescription = fact.event_date
      ? `Event date · ${formatRecordDate(fact.event_date)}`
      : fact.source.document_date
        ? `Document date; event date not recorded · ${formatRecordDate(fact.source.document_date)}`
        : 'Event date not recorded'
    return {
      id: `fact-${fact.fact_id}`,
      date: eventDate,
      dateDescription,
      title: fact.label,
      details: formatFactValue(fact),
      sourceLabel: `${fact.source.document_title} · page ${fact.source.page_no}`,
      documentId: fact.source.document_id,
      pageNo: fact.source.page_no,
    }
  })

  const historyItems = records.history_entries.map((entry): TimelineItem => {
    const date = entry.start_date ?? entry.end_date
    return {
      id: `history-${entry.id}`,
      date,
      dateDescription: entry.start_date
        ? `History start date · ${formatRecordDate(entry.start_date)}`
        : entry.end_date
          ? `History end date · ${formatRecordDate(entry.end_date)}`
          : 'Patient-record date not recorded',
      title: historyTitle(entry),
      details: entry.details ?? '',
      sourceLabel: 'Patient-entered · not clinician-verified',
    }
  })

  const visitItems = records.doctor_visits.map((visit): TimelineItem => ({
    id: `visit-${visit.id}`,
    date: visit.visit_date,
    dateDescription: `Visit date · ${formatRecordDate(visit.visit_date)}`,
    title: `Visit · ${visit.institution_name}`,
    details: [
      visit.doctor_name,
      visit.follow_up_needed ? 'Follow-up planned' : '',
      visit.follow_up_date ? `Follow-up date: ${formatRecordDate(visit.follow_up_date)}` : '',
      visit.follow_up_notes ?? '',
    ].filter(Boolean).join(' · '),
    sourceLabel: 'Patient-entered appointment record',
  }))

  return [...factItems, ...historyItems, ...visitItems].sort((left, right) => {
    if (left.date === right.date) return left.id.localeCompare(right.id)
    if (!left.date) return 1
    if (!right.date) return -1
    return right.date.localeCompare(left.date)
  })
}

export function isLaboratoryFact(fact: PatientRecordFact): boolean {
  const category = fact.category.toLocaleLowerCase().replaceAll(/[_-]+/g, ' ').trim()
  return /^(?:lab|laboratory)(?:\s+(?:result|test))?s?$/.test(category)
}

function trendLabel(label: string): string {
  return METRIC_LABELS.find(([pattern]) => pattern.test(label))?.[1] ?? label.trim()
}

export function recordedMeasurements(facts: PatientRecordFact[]): PatientRecordFact[] {
  return facts.filter((fact) => {
    const statement = fact.statement_type.toLocaleLowerCase()
    return fact.category.toLocaleLowerCase() === 'measurement'
      && (statement === 'measured_result' || statement === 'quoted_result')
  }).sort((left, right) => {
    const leftDate = left.event_date ?? left.source.document_date
    const rightDate = right.event_date ?? right.source.document_date
    if (leftDate === rightDate) return left.fact_id.localeCompare(right.fact_id)
    if (!leftDate) return 1
    if (!rightDate) return -1
    return leftDate.localeCompare(rightDate)
  })
}

export function buildRecordedTrends(facts: PatientRecordFact[]): Trend[] {
  const grouped = new Map<string, Trend>()
  for (const fact of recordedMeasurements(facts)) {
    const label = trendLabel(fact.label)
    const key = `${label.toLocaleLowerCase()}|${fact.unit.toLocaleLowerCase()}`
    const trend = grouped.get(key) ?? { label, unit: fact.unit, facts: [] }
    trend.facts.push(fact)
    grouped.set(key, trend)
  }
  return [...grouped.values()].filter((trend) => trend.facts.length > 1)
}

export function upcomingVisits(visits: DoctorVisit[], today = localDateString()): DoctorVisit[] {
  return visits
    .filter((visit) => visit.follow_up_needed && visit.follow_up_date && visit.follow_up_date >= today)
    .sort((left, right) => (left.follow_up_date ?? '').localeCompare(right.follow_up_date ?? ''))
}
