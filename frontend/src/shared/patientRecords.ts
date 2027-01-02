import type {
  DoctorVisit,
  HistoryEntry,
  PatientRecordFact,
  PatientRecordFactSource,
  PatientRecords,
} from './api'

export type TimelineItem = {
  id: string
  date: string | null
  dateDescription: string
  title: string
  details: string
  sourceLabel: string
  sources?: PatientRecordFactSource[]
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
  [/\bbp\b/i, 'Blood pressure'],
  [/\btemperature\b/i, 'Temperature'],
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

const MONTH_NUMBERS: Record<string, string> = {
  jan: '01', january: '01',
  feb: '02', february: '02',
  mar: '03', march: '03',
  apr: '04', april: '04',
  may: '05',
  jun: '06', june: '06',
  jul: '07', july: '07',
  aug: '08', august: '08',
  sep: '09', september: '09',
  oct: '10', october: '10',
  nov: '11', november: '11',
  dec: '12', december: '12',
}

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
  const factItems = deduplicateHealthFacts(records.facts).map((fact): TimelineItem => {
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
      sources: factSources(fact),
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

function trendUnit(label: string, fact: PatientRecordFact): string {
  if (label !== 'Blood pressure') return fact.unit
  const unit = fact.unit.replaceAll(/\s+/g, '')
  if (/^mmhg$/i.test(unit) || (!unit && /\bmm\s*hg\b/i.test(fact.value))) return 'mmHg'
  return fact.unit
}

export function factSources(fact: PatientRecordFact): PatientRecordFactSource[] {
  return fact.sources?.length
    ? fact.sources
    : [{ ...fact.source, review_status: fact.review_status }]
}

type FactDateIdentity = {
  precision: 'day' | 'month'
  value: string
}

function dateIdentity(fact: PatientRecordFact): FactDateIdentity | null {
  const quote = fact.date_quote?.trim()
  if (quote) {
    const isoDate = quote.match(/\b(\d{4})-(\d{1,2})-(\d{1,2})\b/)
    if (isoDate) {
      const [, year, month, day] = isoDate
      return {
        precision: 'day',
        value: `${year}-${month.padStart(2, '0')}-${day.padStart(2, '0')}`,
      }
    }

    const isoMonth = quote.match(/\b(\d{4})-(\d{1,2})\b/)
    if (isoMonth) {
      const [, year, month] = isoMonth
      return { precision: 'month', value: `${year}-${month.padStart(2, '0')}` }
    }

    const monthPattern = 'jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?'
    const dayMonthYear = quote.match(new RegExp(`\\b(\\d{1,2})\\s+(${monthPattern})\\.?\\s+(\\d{4})\\b`, 'i'))
    const monthDayYear = quote.match(new RegExp(`\\b(${monthPattern})\\.?\\s+(\\d{1,2}),?\\s+(\\d{4})\\b`, 'i'))
    if (dayMonthYear) {
      const [, day, month, year] = dayMonthYear
      return {
        precision: 'day',
        value: `${year}-${MONTH_NUMBERS[month.toLocaleLowerCase()]}-${day.padStart(2, '0')}`,
      }
    }
    if (monthDayYear) {
      const [, month, day, year] = monthDayYear
      return {
        precision: 'day',
        value: `${year}-${MONTH_NUMBERS[month.toLocaleLowerCase()]}-${day.padStart(2, '0')}`,
      }
    }
    const namedMonth = quote.match(new RegExp(`\\b(${monthPattern})\\.?\\s+(\\d{4})\\b`, 'i'))
    if (namedMonth) {
      const [, month, year] = namedMonth
      return { precision: 'month', value: `${year}-${MONTH_NUMBERS[month.toLocaleLowerCase()]}` }
    }
  }
  if (fact.event_date) return { precision: 'day', value: fact.event_date }
  return null
}

function resultValueIdentity(label: string, fact: PatientRecordFact): string {
  const value = fact.value.trim().toLocaleLowerCase().replaceAll(',', '')
  if (label === 'Blood pressure') {
    const bloodPressure = value.match(
      /^\s*(?:(?:blood\s*pressure|bp)\s*[:=-]?\s*)?([\d.]+)\s*\/\s*([\d.]+)\s*(?:mm\s*hg)?\s*$/i,
    )
    if (bloodPressure) return `${Number(bloodPressure[1])}/${Number(bloodPressure[2])}`
  }

  const statusFreeValue = value.replace(/\s*\([hl]\)\s*$/i, '')
  const unit = trendUnit(label, fact).trim()
  if (!unit) return statusFreeValue.replaceAll(/\s+/g, '')
  const escapedUnit = unit.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return statusFreeValue.replace(new RegExp(`\\s*${escapedUnit}\\s*$`, 'i'), '').replaceAll(/\s+/g, '')
}

function factSourcesUnique(facts: PatientRecordFact[]): PatientRecordFactSource[] {
  const sources = new Map<string, PatientRecordFactSource>()
  for (const fact of facts) {
    for (const source of factSources(fact)) {
      const key = `${source.document_id}|${source.page_no}`
      const previous = sources.get(key)
      if (!previous || (source.review_status === 'reviewed' && previous.review_status !== 'reviewed')) {
        sources.set(key, source)
      }
    }
  }
  return [...sources.values()]
}

function factsShareDocument(first: PatientRecordFact, second: PatientRecordFact): boolean {
  const firstDocumentIds = new Set(factSources(first).map((source) => source.document_id))
  return factSources(second).some((source) => firstDocumentIds.has(source.document_id))
}

function mergeEquivalentFacts(
  first: PatientRecordFact,
  second: PatientRecordFact,
): PatientRecordFact {
  const firstIsReviewed = factSources(first).some((source) => source.review_status === 'reviewed')
  const secondIsReviewed = factSources(second).some((source) => source.review_status === 'reviewed')
  const primary = !firstIsReviewed && secondIsReviewed ? second : first
  const sources = factSourcesUnique([first, second])
  return {
    ...primary,
    date_quote: primary.date_quote ?? first.date_quote ?? second.date_quote,
    review_status: sources.some((source) => source.review_status === 'reviewed')
      ? 'reviewed'
      : primary.review_status,
    sources,
  }
}

type DatedFactGroup = {
  baseKey: string
  date: FactDateIdentity
  fact: PatientRecordFact
  firstIndex: number
}

export function deduplicateHealthFacts(facts: PatientRecordFact[]): PatientRecordFact[] {
  const groups = new Map<string, DatedFactGroup>()
  const ungrouped: Array<{ fact: PatientRecordFact; index: number }> = []

  facts.forEach((fact, index) => {
    const statement = fact.statement_type.toLocaleLowerCase()
    const isHealthResult = (isLaboratoryFact(fact) || fact.category.toLocaleLowerCase() === 'measurement')
      && (statement === 'measured_result' || statement === 'quoted_result')
    const date = dateIdentity(fact)
    if (!isHealthResult || !date) {
      ungrouped.push({ fact, index })
      return
    }

    const label = trendLabel(fact.label)
    const unit = trendUnit(label, fact).toLocaleLowerCase().replaceAll(/\s+/g, '')
    const context = fact.label.match(/\b(?:on|at)\s+(?:admission|discharge)\b/i)?.[0].toLocaleLowerCase() ?? ''
    const baseKey = JSON.stringify([
      label.toLocaleLowerCase(),
      context,
      unit,
      resultValueIdentity(label, fact),
    ])
    const identityKey = JSON.stringify([baseKey, date.precision, date.value])
    let groupKey = identityKey
    const existing = groups.get(groupKey)
    if (existing && factsShareDocument(existing.fact, fact)) {
      // Identical readings within one document may be separate measurements.
      groupKey = JSON.stringify([identityKey, fact.fact_id, fact.source.document_id, fact.source.page_no])
    }
    const matchingGroup = groups.get(groupKey)
    if (matchingGroup) {
      matchingGroup.fact = mergeEquivalentFacts(matchingGroup.fact, fact)
    } else {
      groups.set(groupKey, { baseKey, date, fact, firstIndex: index })
    }
  })

  const exactGroupsByMonth = new Map<string, DatedFactGroup[]>()
  for (const group of groups.values()) {
    if (group.date.precision !== 'day') continue
    const monthKey = JSON.stringify([group.baseKey, group.date.value.slice(0, 7)])
    const monthGroups = exactGroupsByMonth.get(monthKey) ?? []
    monthGroups.push(group)
    exactGroupsByMonth.set(monthKey, monthGroups)
  }

  const removedMonthGroups = new Set<string>()
  for (const [monthKey, monthGroup] of groups) {
    if (monthGroup.date.precision !== 'month') continue
    const lookupKey = JSON.stringify([monthGroup.baseKey, monthGroup.date.value])
    const exactMatches = (exactGroupsByMonth.get(lookupKey) ?? []).filter((group) => (
      !factsShareDocument(group.fact, monthGroup.fact)
    ))
    if (exactMatches.length !== 1) continue
    const dayGroup = exactMatches[0]
    dayGroup.fact = mergeEquivalentFacts(dayGroup.fact, monthGroup.fact)
    dayGroup.firstIndex = Math.min(dayGroup.firstIndex, monthGroup.firstIndex)
    removedMonthGroups.add(monthKey)
  }

  const groupedFacts = [...groups.entries()]
    .filter(([key]) => !removedMonthGroups.has(key))
    .map(([, group]) => ({ fact: group.fact, index: group.firstIndex }))
  return [...ungrouped, ...groupedFacts]
    .sort((left, right) => left.index - right.index)
    .map(({ fact }) => fact)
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
    const unit = trendUnit(label, fact)
    const key = `${label.toLocaleLowerCase()}|${unit.toLocaleLowerCase()}`
    const trend = grouped.get(key) ?? { label, unit, facts: [] }
    trend.facts.push(fact)
    grouped.set(key, trend)
  }
  return [...grouped.values()].filter((trend) => trend.facts.length > 1)
}

export function buildLaboratoryTrends(facts: PatientRecordFact[]): Trend[] {
  const grouped = new Map<string, Trend>()
  for (const fact of facts) {
    const statement = fact.statement_type.toLocaleLowerCase()
    if (
      !isLaboratoryFact(fact)
      || (fact.review_status !== 'reviewed' && fact.review_status !== 'ai_extracted')
      || (statement !== 'measured_result' && statement !== 'quoted_result')
    ) continue

    const label = trendLabel(fact.label)
    const unit = trendUnit(label, fact)
    const key = `${label.toLocaleLowerCase()}|${unit.toLocaleLowerCase()}`
    const trend = grouped.get(key) ?? { label, unit, facts: [] }
    trend.facts.push(fact)
    grouped.set(key, trend)
  }
  return [...grouped.values()]
    .map((trend) => ({
      ...trend,
      facts: [...trend.facts].sort((left, right) => {
        const leftDate = left.event_date ?? left.source.document_date
        const rightDate = right.event_date ?? right.source.document_date
        if (leftDate === rightDate) return left.fact_id.localeCompare(right.fact_id)
        if (!leftDate) return 1
        if (!rightDate) return -1
        return leftDate.localeCompare(rightDate)
      }),
    }))
    .filter((trend) => trend.facts.length > 1)
}

export function combineTrends(groups: Trend[][]): Trend[] {
  const combined = new Map<string, Trend>()
  for (const trend of groups.flat()) {
    const key = `${trend.label.toLocaleLowerCase()}|${trend.unit.toLocaleLowerCase()}`
    const existing = combined.get(key)
    if (!existing) {
      combined.set(key, { ...trend, facts: [...trend.facts] })
      continue
    }
    existing.facts = deduplicateHealthFacts([...existing.facts, ...trend.facts]).sort((left, right) => {
      const leftDate = left.event_date ?? left.source.document_date
      const rightDate = right.event_date ?? right.source.document_date
      if (leftDate === rightDate) return left.fact_id.localeCompare(right.fact_id)
      if (!leftDate) return 1
      if (!rightDate) return -1
      return leftDate.localeCompare(rightDate)
    })
  }
  return [...combined.values()]
}

export function upcomingVisits(visits: DoctorVisit[], today = localDateString()): DoctorVisit[] {
  return visits
    .filter((visit) => visit.follow_up_needed && visit.follow_up_date && visit.follow_up_date >= today)
    .sort((left, right) => (left.follow_up_date ?? '').localeCompare(right.follow_up_date ?? ''))
}
