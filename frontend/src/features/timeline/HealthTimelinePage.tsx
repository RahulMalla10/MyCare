import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { api } from '../../shared/api'
import { LoadingSkeleton } from '../../shared/LoadingSkeleton'
import {
  buildHealthTimeline,
  buildLaboratoryTrends,
  buildRecordedTrends,
  combineTrends,
  deduplicateHealthFacts,
  factSources,
  formatFactValue,
  formatRecordDate,
  isLaboratoryFact,
  recordedMeasurements,
} from '../../shared/patientRecords'
import { usePatientRecords } from '../../shared/usePatientRecords'
import type {
  AnalyzedHealthResult,
  PatientDocumentAnalysis,
  PatientDocumentAnalysisProgress,
  PatientRecordFact,
} from '../../shared/api'
import type { PortalSection } from '../dashboard/DashboardPage'
import './HealthTimelinePage.css'

type Trend = ReturnType<typeof buildRecordedTrends>[number]
type TrendPoint = {
  fact: PatientRecordFact
  date: string
  dateKind: 'event' | 'document'
  timestamp: number
  values: number[]
}
type TrendSeries = {
  label: string
  values: number[]
}

type HealthTimelinePageProps = {
  onNavigate: (section: PortalSection) => void
}

function analysisProgressLabel(progress: PatientDocumentAnalysisProgress | null): string {
  if (!progress) return 'Connecting to the local analyzer'
  if (progress.stage === 'preparing_documents') {
    return progress.total > 0
      ? `Preparing document pages · ${progress.current} of ${progress.total}`
      : 'Preparing document pages'
  }
  if (progress.stage === 'reading_chunks') {
    return progress.total > 0
      ? `Reading text chunks · ${Math.min(progress.current + 1, progress.total)} of ${progress.total}`
      : 'Reading text chunks'
  }
  if (progress.stage === 'checking_sources') {
    return progress.total > 0
      ? `Checking extracted details · ${progress.current} of ${progress.total} chunks`
      : 'Checking extracted details against their sources'
  }
  return 'Finishing verified results'
}

function FactSource({ fact }: { fact: PatientRecordFact }) {
  return factSources(fact).map((source) => (
    <span className="timeline-source-item" key={`${source.document_id}-${source.page_no}`}>
      <a
        href={api.documentFileUrl(source.document_id)}
        target="_blank"
        rel="noreferrer"
      >
        {source.document_title} · page {source.page_no}
      </a>
      <small>
        {source.review_status === 'ai_extracted' ? 'AI-extracted · verify source' : 'Reviewed document fact'}
      </small>
    </span>
  ))
}

function FactCard({ fact }: { fact: PatientRecordFact }) {
  const date = fact.event_date
    ? `Event date · ${formatRecordDate(fact.event_date)}`
    : fact.date_quote
      ? `Date text · ${fact.date_quote}`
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
      </p>
    </li>
  )
}

function trendValues(trend: Trend, fact: PatientRecordFact): number[] | null {
  if (trend.label === 'Blood pressure') {
    const match = fact.value.match(/^\s*(?:(?:blood\s*pressure|bp)\s*[:=-]?\s*)?([\d,]+(?:\.\d+)?)\s*\/\s*([\d,]+(?:\.\d+)?)\s*(?:mm\s*hg)?\s*$/i)
    return match ? match.slice(1).map((value) => Number(value.replaceAll(',', ''))) : null
  }

  const escapedUnit = trend.unit.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const suffix = trend.unit ? `(?:\\s*${escapedUnit})?` : ''
  const match = fact.value.match(new RegExp(`^\\s*([+-]?[\\d,]+(?:\\.\\d+)?)(?:\\s*\\([HL]\\))?${suffix}\\s*$`, 'i'))
  return match ? [Number(match[1].replaceAll(',', ''))] : null
}

function chartPoints(trend: Trend): TrendPoint[] | null {
  const points: TrendPoint[] = []
  for (const fact of trend.facts) {
    const date = fact.event_date ?? fact.source.document_date
    const values = trendValues(trend, fact)
    if (!date || !/^\d{4}-\d{2}-\d{2}$/.test(date) || !values || !values.every(Number.isFinite)) continue
    const timestamp = new Date(`${date}T12:00:00`).getTime()
    if (!Number.isFinite(timestamp)) continue
    points.push({
      fact,
      date,
      dateKind: fact.event_date ? 'event' : 'document',
      timestamp,
      values,
    })
  }
  points.sort((left, right) => left.timestamp - right.timestamp)
  if (points.length < 2) return null
  return points
}

function TrendChart({ trend, points }: { trend: Trend; points: TrendPoint[] }) {
  const [expanded, setExpanded] = useState(false)
  const [hoveredPoint, setHoveredPoint] = useState<{
    seriesLabel: string
    value: number
    point: TrendPoint
  } | null>(null)
  const expandButtonRef = useRef<HTMLButtonElement>(null)
  const wasExpandedRef = useRef(false)
  const series: TrendSeries[] = trend.label === 'Blood pressure'
    ? [
      { label: 'Upper value', values: points.map((point) => point.values[0]) },
      { label: 'Lower value', values: points.map((point) => point.values[1]) },
    ]
    : [{ label: trend.label, values: points.map((point) => point.values[0]) }]
  const width = Math.max(expanded ? 960 : 640, points.length * (expanded ? 120 : 92))
  const height = expanded ? 420 : 248
  const left = expanded ? 78 : 62
  const right = 18
  const top = 20
  const bottom = 56
  const plotWidth = width - left - right
  const plotHeight = height - top - bottom
  const allValues = series.flatMap((line) => line.values)
  const minimum = Math.min(...allValues)
  const maximum = Math.max(...allValues)
  const padding = maximum === minimum ? Math.max(Math.abs(maximum) * 0.1, 1) : (maximum - minimum) * 0.1
  const lowerBound = minimum - padding
  const upperBound = maximum + padding
  const firstTimestamp = points[0].timestamp
  const lastTimestamp = points[points.length - 1].timestamp
  const pointsAtTimestamp = new Map<number, number[]>()
  points.forEach((point, index) => {
    const indices = pointsAtTimestamp.get(point.timestamp)
    if (indices) {
      indices.push(index)
    } else {
      pointsAtTimestamp.set(point.timestamp, [index])
    }
  })
  const xForTimestamp = (timestamp: number) => firstTimestamp === lastTimestamp
    ? left + plotWidth / 2
    : left + (timestamp - firstTimestamp) / (lastTimestamp - firstTimestamp) * plotWidth
  const x = (index: number) => {
    const point = points[index]
    const peers = pointsAtTimestamp.get(point.timestamp) ?? [index]
    const offset = (peers.indexOf(index) - (peers.length - 1) / 2) * 12
    return Math.min(width - right, Math.max(left, xForTimestamp(point.timestamp) + offset))
  }
  const y = (value: number) => top + (upperBound - value) / (upperBound - lowerBound) * plotHeight
  const yTicks = [upperBound, (upperBound + lowerBound) / 2, lowerBound]
  const colors = ['#276749', '#315d88']
  const yAxisLabel = `${trend.label}${trend.unit ? ` (${trend.unit})` : ''}`

  useEffect(() => {
    if (expanded) {
      wasExpandedRef.current = true
      expandButtonRef.current?.focus()
    } else if (wasExpandedRef.current) {
      wasExpandedRef.current = false
      expandButtonRef.current?.focus()
    }
  }, [expanded])

  function handleExpandedKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (!expanded) return
    if (event.key === 'Escape') {
      event.preventDefault()
      setExpanded(false)
      return
    }
    if (event.key !== 'Tab') return

    const focusable = event.currentTarget.querySelectorAll<HTMLElement>(
      'button:not(:disabled), circle[tabindex="0"]',
    )
    const first = focusable.item(0)
    const last = focusable.item(focusable.length - 1)
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault()
      last.focus()
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault()
      first.focus()
    }
  }

  return (
    <>
      {expanded && (
        <div
          className="timeline-chart-backdrop"
          aria-hidden="true"
          onClick={() => setExpanded(false)}
        />
      )}
      <figure
        className={`timeline-chart${expanded ? ' timeline-chart--expanded' : ''}`}
        role={expanded ? 'dialog' : undefined}
        aria-modal={expanded || undefined}
        aria-label={expanded ? `Expanded ${trend.label} trend graph` : undefined}
        onKeyDown={handleExpandedKeyDown}
      >
        <div className="timeline-chart-actions">
          <button
            ref={expandButtonRef}
            type="button"
            aria-expanded={expanded}
            onClick={() => setExpanded((current) => !current)}
          >
            {expanded ? 'Close enlarged graph' : 'Enlarge graph'}
          </button>
        </div>
        <figcaption>
          X-axis: event date, or document date if the event date is not recorded. Y-axis: {yAxisLabel}. Values without a usable date remain listed below; the scale is fitted to these records, not a target range or clinical interpretation.
        </figcaption>
        <div className="timeline-chart-scroll">
          <svg
            width={width}
            height={height}
            viewBox={`0 0 ${width} ${height}`}
            role="img"
            aria-label={`${trend.label}${trend.unit ? ` in ${trend.unit}` : ''} values by date; scale fitted to recorded values, with no target range`}
          >
            <title>{trend.label} recorded values over time</title>
            <text
              x={left + plotWidth / 2}
              y={height - 8}
              textAnchor="middle"
              className="timeline-chart-axis-label"
            >
              Date
            </text>
            <text
              transform={`translate(16 ${top + plotHeight / 2}) rotate(-90)`}
              textAnchor="middle"
              className="timeline-chart-axis-label"
            >
              {yAxisLabel}
            </text>
            {yTicks.map((value) => {
              const gridY = y(value)
              return (
                <g key={value}>
                  <line x1={left} x2={width - right} y1={gridY} y2={gridY} className="timeline-chart-gridline" />
                  <text x={left - 8} y={gridY + 4} textAnchor="end" className="timeline-chart-y-label">
                    {value.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                  </text>
                </g>
              )
            })}
            {series.map((line, seriesIndex) => (
              <g key={line.label}>
                <polyline
                  points={line.values.map((value, index) => `${x(index)},${y(value)}`).join(' ')}
                  fill="none"
                  stroke={colors[seriesIndex]}
                  strokeWidth="3"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                {line.values.map((value, index) => {
                  const point = points[index]
                  return (
                    <circle
                      key={`${line.label}-${point.fact.fact_id}`}
                      cx={x(index)}
                      cy={y(value)}
                      r="5"
                      fill={colors[seriesIndex]}
                      tabIndex={0}
                      aria-label={`${line.label}${point.fact.label.toLocaleLowerCase() !== line.label.toLocaleLowerCase() ? ` (${point.fact.label})` : ''}: ${value} ${trend.unit}; recorded as ${formatFactValue(point.fact)} on ${formatRecordDate(point.date)}; ${factSources(point.fact).map((source) => `${source.document_title}, page ${source.page_no}`).join('; ')}`}
                      onMouseEnter={() => setHoveredPoint({ seriesLabel: line.label, value, point })}
                      onMouseLeave={() => setHoveredPoint(null)}
                      onFocus={() => setHoveredPoint({ seriesLabel: line.label, value, point })}
                      onBlur={() => setHoveredPoint(null)}
                    >
                      <title>
                        {`${line.label}${point.fact.label.toLocaleLowerCase() !== line.label.toLocaleLowerCase() ? ` (${point.fact.label})` : ''}: ${value} ${trend.unit} · recorded as ${formatFactValue(point.fact)} · ${point.dateKind === 'event' ? 'Event date' : 'Document date; event date not recorded'} · ${formatRecordDate(point.date)} · ${factSources(point.fact).map((source) => `${source.document_title}, page ${source.page_no}`).join('; ')}`}
                      </title>
                    </circle>
                  )
                })}
              </g>
            ))}
            {[...new Map(points.map((point) => [point.timestamp, point])).values()].map((point) => (
              <text key={point.timestamp} x={xForTimestamp(point.timestamp)} y={height - 22} textAnchor="middle" className="timeline-chart-date" aria-hidden="true">
                {new Date(`${point.date}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}
              </text>
            ))}
          </svg>
        </div>
        {hoveredPoint && (
          <div className="timeline-chart-tooltip" role="status" aria-live="polite">
            <strong>
              {hoveredPoint.seriesLabel}
              {hoveredPoint.point.fact.label.toLocaleLowerCase() !== hoveredPoint.seriesLabel.toLocaleLowerCase()
                ? ` · ${hoveredPoint.point.fact.label}`
                : ''}
              : {hoveredPoint.value}{trend.unit ? ` ${trend.unit}` : ''}
            </strong>
            <span>
              Recorded as {formatFactValue(hoveredPoint.point.fact)} · {hoveredPoint.point.dateKind === 'event'
                ? 'Event date'
                : 'Document date; event date not recorded'} · {formatRecordDate(hoveredPoint.point.date)}
            </span>
            {factSources(hoveredPoint.point.fact).map((source) => (
              <a
                href={api.documentFileUrl(source.document_id)}
                target="_blank"
                rel="noreferrer"
                key={`${source.document_id}-${source.page_no}`}
              >
                {source.document_title} · page {source.page_no}
              </a>
            ))}
          </div>
        )}
        {series.length > 1 && (
          <ul className="timeline-chart-legend" aria-label="Blood pressure values">
            {series.map((line, index) => (
              <li key={line.label}>
                <span style={{ backgroundColor: colors[index] }} aria-hidden="true" />
                {line.label}
              </li>
            ))}
          </ul>
        )}
      </figure>
    </>
  )
}

function asAnalyzedFact(result: AnalyzedHealthResult): PatientRecordFact {
  return {
    fact_id: result.result_id,
    category: result.category,
    label: result.label,
    value: result.value,
    unit: result.unit,
    event_date: result.event_date,
    date_quote: result.date_quote,
    snippet: result.quote,
    statement_type: 'measured_result',
    source_type: 'LOCAL_AI_EXTRACTED',
    review_status: 'ai_extracted',
    source: result.source,
  }
}

export function HealthTimelinePage({ onNavigate }: HealthTimelinePageProps) {
  const { records, loading, error, retry } = usePatientRecords()
  const [documentAnalysis, setDocumentAnalysis] = useState<PatientDocumentAnalysis | null>(null)
  const [analysisLoading, setAnalysisLoading] = useState(false)
  const [analysisError, setAnalysisError] = useState('')
  const [analysisProgress, setAnalysisProgress] = useState<PatientDocumentAnalysisProgress | null>(null)

  if (loading) return <LoadingSkeleton label="Loading your health timeline" variant="dashboard" />
  if (error || !records) {
    return (
      <div className="timeline-error" role="alert">
        <p>{error || 'Your health timeline could not be loaded.'}</p>
        <button type="button" className="timeline-button" onClick={retry}>Retry</button>
      </div>
    )
  }

  async function analyzeDocuments() {
    setAnalysisLoading(true)
    setAnalysisProgress(null)
    setAnalysisError('')
    setDocumentAnalysis(null)
    try {
      setDocumentAnalysis(await api.analyzePatientDocuments(setAnalysisProgress))
    } catch (analysisRequestError) {
      setAnalysisError(
        analysisRequestError instanceof Error
          ? analysisRequestError.message
          : 'Uploaded documents could not be analyzed locally.',
      )
    } finally {
      setAnalysisLoading(false)
    }
  }

  const timeline = buildHealthTimeline(records)
  const analyzedFacts = documentAnalysis?.results.map(asAnalyzedFact) ?? []
  const canonicalFacts = deduplicateHealthFacts([...records.facts, ...analyzedFacts])
  const reviewedFacts = canonicalFacts.filter((fact) => fact.review_status === 'reviewed')
  const unreviewedFacts = canonicalFacts.filter((fact) => fact.review_status !== 'reviewed')
  const labResults = reviewedFacts.filter(isLaboratoryFact)
  const measurements = recordedMeasurements(reviewedFacts)
  const aiLabResults = unreviewedFacts.filter(isLaboratoryFact)
  const analyzedMeasurements = unreviewedFacts.filter((fact) => fact.category.toLocaleLowerCase() === 'measurement')
  const trends = combineTrends([
    buildRecordedTrends(canonicalFacts),
    buildLaboratoryTrends(canonicalFacts),
  ])
  const measurementTrendFactIds = new Set(trends.flatMap((trend) => trend.facts.map((fact) => fact.fact_id)))
  const singleMeasurements = measurements.filter((fact) => !measurementTrendFactIds.has(fact.fact_id))
  const singleAnalyzedMeasurements = analyzedMeasurements.filter(
    (fact) => !measurementTrendFactIds.has(fact.fact_id),
  )
  return (
    <div className="health-timeline-page">
      <header className="timeline-heading">
        <p className="timeline-eyebrow">Your records</p>
        <h1>Health timeline</h1>
        <p>Dated results and records with source links. Missing dates and clinical meaning are not inferred.</p>
        <button type="button" className="timeline-button" onClick={() => onNavigate('visit')}>Prepare visit sheet</button>
        <button
          type="button"
          className="timeline-button"
          onClick={() => void analyzeDocuments()}
          disabled={analysisLoading || records.document_count === 0}
        >
          {analysisLoading ? 'Analyzing documents…' : 'Analyze all uploaded documents'}
        </button>
        {analysisLoading && (
          <div className="timeline-analysis-state" role="status" aria-live="polite">
            <div className="timeline-analysis-label">
              <span className="timeline-analysis-pulse" aria-hidden="true" />
              <strong>{analysisProgressLabel(analysisProgress)}</strong>
            </div>
            {analysisProgress && analysisProgress.total > 0 ? (
              <progress
                className="timeline-analysis-progress"
                max={analysisProgress.total}
                value={analysisProgress.stage === 'finalizing' ? analysisProgress.total : analysisProgress.current}
                aria-label="Document analysis progress"
              />
            ) : (
              <div className="timeline-analysis-indeterminate" aria-hidden="true"><span /></div>
            )}
            <div className="timeline-analysis-shimmer" aria-hidden="true">
              <span /><span /><span />
            </div>
          </div>
        )}
        {analysisError && <p className="timeline-error" role="alert">{analysisError}</p>}
        {documentAnalysis && (
          <p className="timeline-status" role="status">
            Scanned {documentAnalysis.documents_scanned} documents and {documentAnalysis.pages_scanned} pages;
            {' '}{documentAnalysis.results.length} possible results found. Verify each source.
          </p>
        )}
        {documentAnalysis?.unverified_result_count ? (
          <p className="timeline-error" role="alert">
            {documentAnalysis.unverified_result_count} result(s) could not be verified and were omitted.
          </p>
        ) : null}
        {documentAnalysis?.incomplete_documents.map((document) => (
          <p className="timeline-error" role="alert" key={document.document_id}>
            {document.document_title}: {document.reason}
          </p>
        ))}
      </header>

      <section className="timeline-section" aria-labelledby="lab-results-title">
        <div className="timeline-section-heading">
          <h2 id="lab-results-title">Laboratory results</h2>
          <p>Reviewed results and separately labeled local-AI findings are linked to their source pages.</p>
        </div>
        {labResults.length === 0 && aiLabResults.length === 0 ? (
          <p className="timeline-empty">No laboratory results have been recorded or extracted for review.</p>
        ) : null}
        {labResults.length > 0 && (
          <ul className="timeline-fact-list">
            {labResults.map((fact) => <FactCard fact={fact} key={fact.fact_id} />)}
          </ul>
        )}
        {aiLabResults.length > 0 && (
          <>
            <h3>Results found by local AI · verify in source</h3>
            <ul className="timeline-fact-list">
              {aiLabResults.map((fact) => <FactCard fact={fact} key={fact.fact_id} />)}
            </ul>
          </>
        )}
      </section>

      <section className="timeline-section" aria-labelledby="recorded-trends-title">
        <div className="timeline-section-heading">
          <h2 id="recorded-trends-title">Recorded trends</h2>
          <p>Comparable, dated numeric values are charted as recorded; exact values and sources remain listed below. No clinical interpretation is provided.</p>
        </div>
        {trends.length === 0 && singleMeasurements.length === 0 && singleAnalyzedMeasurements.length === 0 ? (
          <p className="timeline-empty">No repeated or other reviewed measurements were found.</p>
        ) : (
          <>
            {trends.map((trend) => {
              const points = chartPoints(trend)
              return (
                <section className="timeline-trend" aria-label={trend.label} key={`${trend.label}-${trend.unit}`}>
                  <h3>{trend.label}</h3>
                  {points && <TrendChart trend={trend} points={points} />}
                  {trend.facts.some((fact) => factSources(fact).some((source) => source.review_status === 'ai_extracted')) && (
                    <p className="timeline-status">Includes AI-extracted values; verify each source.</p>
                  )}
                  <ol>
                    {trend.facts.map((fact) => (
                      <li key={fact.fact_id}>
                        <div>
                          {fact.label.toLocaleLowerCase() !== trend.label.toLocaleLowerCase() && (
                            <span className="timeline-trend-context">{fact.label}</span>
                          )}
                          <strong>{formatFactValue(fact)}</strong>
                          <span>{fact.event_date
                            ? `Event date · ${formatRecordDate(fact.event_date)}`
                            : fact.date_quote
                              ? `Date text · ${fact.date_quote}`
                            : fact.source.document_date
                              ? `Document date · ${formatRecordDate(fact.source.document_date)}`
                              : 'Date not recorded'}</span>
                          {factSources(fact).some((source) => source.review_status === 'ai_extracted') && (
                            <small>Includes AI-extracted source · verify source</small>
                          )}
                        </div>
                        <FactSource fact={fact} />
                      </li>
                    ))}
                  </ol>
                </section>
              )
            })}
            {singleMeasurements.length > 0 && (
              <section className="timeline-single-measurements" aria-labelledby="single-measurements-title">
                <h3 id="single-measurements-title">Other recorded measurements</h3>
                <ul className="timeline-fact-list">
                  {singleMeasurements.map((fact) => <FactCard fact={fact} key={fact.fact_id} />)}
                </ul>
              </section>
            )}
            {singleAnalyzedMeasurements.length > 0 && (
              <section className="timeline-single-measurements" aria-labelledby="single-ai-measurements-title">
                <h3 id="single-ai-measurements-title">Other AI-extracted measurements · verify in source</h3>
                <ul className="timeline-fact-list">
                  {singleAnalyzedMeasurements.map((fact) => <FactCard fact={fact} key={fact.fact_id} />)}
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
