import { useEffect, useMemo, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent, SyntheticEvent } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { api } from '../../shared/api'
import { LoadingSkeleton } from '../../shared/LoadingSkeleton'
import type {
  CalendarEvent,
  CalendarEventInput,
  CalendarEventType,
  CalendarListResponse,
  CalendarRecurrence,
  MedicineReminderSuggestion,
  PatientMedicine,
} from '../../shared/api'
import {
  completedOccurrences,
  completionKey,
  dateKey,
  eventKindLabel,
  eventOccursOn,
  formatCalendarDay,
  formatEventTime,
  monthGridDays,
  monthTitle,
  WEEKDAY_LABELS,
} from '../../shared/calendarDates'
import { localDateString } from '../../shared/patientRecords'
import { useConfirmation } from '../../shared/useConfirmation'
import './CalendarPage.css'

type CalendarDraft = {
  event_type: CalendarEventType
  title: string
  notes: string
  start_date: string
  start_time: string
  recurrence: CalendarRecurrence | ''
  repeat_days: number[]
  recurrence_end_date: string
  patient_medicine_id: string
  sourceSuggestion: MedicineReminderSuggestion | null
  sourceVerified: boolean
}

type CalendarPageProps = {
  onDirtyChange?: (dirty: boolean) => void
  expanded?: boolean
  onExpand?: () => void
  onReturnHome?: () => void
  alarmSoundEnabled?: boolean
  alarmSoundError?: string
  onAlarmSoundChange?: (enabled: boolean) => Promise<void>
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback
}

function newDraft(eventType: CalendarEventType, startDate: string): CalendarDraft {
  return {
    event_type: eventType,
    title: '',
    notes: '',
    start_date: startDate,
    start_time: '',
    recurrence: 'once',
    repeat_days: [],
    recurrence_end_date: '',
    patient_medicine_id: '',
    sourceSuggestion: null,
    sourceVerified: false,
  }
}

function suggestedReminderDraft(suggestion: MedicineReminderSuggestion): CalendarDraft {
  return {
    ...newDraft('medicine', ''),
    title: suggestion.medicine_name,
    notes: `Source quote: “${suggestion.instruction_quote}”\nSource: ${suggestion.source.document_title}, page ${suggestion.source.page_no}`,
    start_time: suggestion.suggested_time ?? '',
    recurrence: suggestion.suggested_recurrence ?? '',
    sourceSuggestion: suggestion,
    sourceVerified: false,
  }
}

function editDraft(event: CalendarEvent): CalendarDraft {
  return {
    event_type: event.event_type,
    title: event.title,
    notes: event.notes ?? '',
    start_date: event.start_date,
    start_time: event.start_time?.slice(0, 5) ?? '',
    recurrence: event.recurrence,
    repeat_days: event.repeat_days,
    recurrence_end_date: event.recurrence_end_date ?? '',
    patient_medicine_id: event.patient_medicine_id?.toString() ?? '',
    sourceSuggestion: null,
    sourceVerified: false,
  }
}

function eventInput(draft: CalendarDraft): CalendarEventInput {
  return {
    event_type: draft.event_type,
    title: draft.title.trim(),
    notes: draft.notes.trim() || null,
    start_date: draft.start_date,
    start_time: draft.start_time || null,
    recurrence: draft.event_type === 'medicine' ? draft.recurrence || 'once' : 'once',
    repeat_days: draft.event_type === 'medicine' && draft.recurrence === 'weekly'
      ? draft.repeat_days
      : [],
    recurrence_end_date: draft.event_type === 'medicine' && draft.recurrence !== 'once'
      ? draft.recurrence_end_date || null
      : null,
    patient_medicine_id: draft.event_type === 'medicine' && draft.patient_medicine_id
      ? Number(draft.patient_medicine_id)
      : null,
  }
}

function recurrenceValue(value: string): CalendarRecurrence | '' {
  return value === 'once' || value === 'daily' || value === 'weekly' ? value : ''
}

function isMedicineReminderSuggestion(value: unknown): value is MedicineReminderSuggestion {
  if (typeof value !== 'object' || value === null
    || !('medicine_name' in value)
    || typeof value.medicine_name !== 'string'
    || !('instruction_quote' in value)
    || typeof value.instruction_quote !== 'string'
    || !('suggested_time' in value)
    || (typeof value.suggested_time !== 'string' && value.suggested_time !== null)
    || !('suggested_recurrence' in value)
    || (value.suggested_recurrence !== null
      && value.suggested_recurrence !== 'once'
      && value.suggested_recurrence !== 'daily'
      && value.suggested_recurrence !== 'weekly')
    || !('source' in value)
    || typeof value.source !== 'object'
    || value.source === null) return false

  const source = value.source
  return 'document_id' in source
    && typeof source.document_id === 'number'
    && Number.isInteger(source.document_id)
    && source.document_id > 0
    && 'document_title' in source
    && typeof source.document_title === 'string'
    && 'document_date' in source
    && (typeof source.document_date === 'string' || source.document_date === null)
    && 'page_no' in source
    && typeof source.page_no === 'number'
    && Number.isInteger(source.page_no)
    && source.page_no > 0
}

function medicineReminderFromState(state: unknown): MedicineReminderSuggestion | null {
  if (typeof state !== 'object' || state === null || !('medicineReminder' in state)) return null
  return isMedicineReminderSuggestion(state.medicineReminder) ? state.medicineReminder : null
}

function sortEvents(events: CalendarEvent[]): CalendarEvent[] {
  return [...events].sort((left, right) => {
    const timeOrder = (left.start_time ?? '').localeCompare(right.start_time ?? '')
    return timeOrder || left.title.localeCompare(right.title)
  })
}

function eventStatus(event: CalendarEvent, completed: boolean): string {
  if (completed) return 'Marked complete by you'
  if (event.event_type === 'medicine') return 'Personal reminder · not a verified instruction'
  if (event.event_type === 'appointment') return 'Planned appointment · entered by you'
  return 'To-do · entered by you'
}

export function CalendarPage({
  onDirtyChange,
  expanded = false,
  onExpand,
  onReturnHome,
  alarmSoundEnabled = false,
  alarmSoundError = '',
  onAlarmSoundChange,
}: CalendarPageProps) {
  const confirm = useConfirmation()
  const location = useLocation()
  const navigate = useNavigate()
  const routeSuggestion = medicineReminderFromState(location.state)
  const [month, setMonth] = useState(() => {
    const now = new Date()
    return new Date(now.getFullYear(), now.getMonth(), 1)
  })
  const [selectedDate, setSelectedDate] = useState(localDateString())
  const [data, setData] = useState<CalendarListResponse | null>(null)
  const [medicines, setMedicines] = useState<PatientMedicine[]>([])
  const [resolvedRequest, setResolvedRequest] = useState('')
  const [calendarFailure, setCalendarFailure] = useState<{ key: string; message: string } | null>(null)
  const [medicineError, setMedicineError] = useState('')
  const [mutationError, setMutationError] = useState('')
  const [notice, setNotice] = useState('')
  const [retry, setRetry] = useState(0)
  const [saving, setSaving] = useState(false)
  const [busyOccurrence, setBusyOccurrence] = useState('')
  const [draft, setDraft] = useState<CalendarDraft | null>(
    () => routeSuggestion ? suggestedReminderDraft(routeSuggestion) : null,
  )
  const [editing, setEditing] = useState<CalendarEvent | null>(null)
  const [notificationMessage, setNotificationMessage] = useState('')
  const [alarmSoundActionError, setAlarmSoundActionError] = useState('')
  const [notificationPermission, setNotificationPermission] = useState(
    () => typeof Notification === 'undefined' ? 'unsupported' : Notification.permission,
  )
  const dialogRef = useRef<HTMLDialogElement>(null)
  const dayButtonRefs = useRef(new Map<string, HTMLButtonElement>())
  const focusDateRef = useRef<string | null>(null)
  const suggestionStateConsumed = useRef(false)

  const days = useMemo(() => monthGridDays(month), [month])
  const weeks = useMemo(
    () => Array.from({ length: 6 }, (_, index) => days.slice(index * 7, index * 7 + 7)),
    [days],
  )
  const rangeStart = dateKey(days[0])
  const rangeEnd = dateKey(days[days.length - 1])
  const requestKey = `${rangeStart}:${rangeEnd}:${retry}`
  const loading = resolvedRequest !== requestKey
  const error = calendarFailure?.key === requestKey ? calendarFailure.message : ''
  const completionSet = useMemo(
    () => completedOccurrences(data?.completions ?? []),
    [data],
  )
  const selectedDay = new Date(`${selectedDate}T12:00:00`)
  const selectedEvents = sortEvents(
    (data?.events ?? []).filter((event) => eventOccursOn(event, selectedDay)),
  )
  const dialogOpen = draft !== null

  useEffect(() => {
    const dialog = dialogRef.current
    if (dialogOpen && dialog && !dialog.open) {
      dialog.showModal()
      return () => {
        if (dialog.open) dialog.close()
      }
    }
    return undefined
  }, [dialogOpen, error, loading])

  useEffect(() => {
    onDirtyChange?.(dialogOpen)
    return () => {
      if (dialogOpen) onDirtyChange?.(false)
    }
  }, [dialogOpen, onDirtyChange])

  useEffect(() => {
    if (focusDateRef.current === selectedDate) {
      dayButtonRefs.current.get(selectedDate)?.focus()
      focusDateRef.current = null
    }
  }, [month, selectedDate])

  useEffect(() => {
    if (!routeSuggestion || suggestionStateConsumed.current) return
    suggestionStateConsumed.current = true
    navigate(location.pathname, { replace: true, state: null })
  }, [location.pathname, location.state, navigate, routeSuggestion])

  useEffect(() => {
    let active = true
    api.listCalendar(rangeStart, rangeEnd)
      .then((result) => {
        if (!active) return
        setData(result)
        setCalendarFailure(null)
      })
      .catch((calendarError: unknown) => {
        if (!active) return
        setData(null)
        setCalendarFailure({
          key: requestKey,
          message: errorMessage(calendarError, 'Your calendar could not be loaded.'),
        })
      })
      .finally(() => {
        if (active) setResolvedRequest(requestKey)
      })
    return () => {
      active = false
    }
  }, [rangeEnd, rangeStart, requestKey])

  useEffect(() => {
    let active = true
    api.listPatientMedicines()
      .then((result) => {
        if (!active) return
        setMedicines(result)
        setMedicineError('')
      })
      .catch((medicineLoadError: unknown) => {
        if (!active) return
        setMedicines([])
        setMedicineError(errorMessage(medicineLoadError, 'Your patient-entered medicine list is unavailable.'))
      })
    return () => {
      active = false
    }
  }, [])

  function shiftMonth(amount: number) {
    setMonth((current) => new Date(current.getFullYear(), current.getMonth() + amount, 1))
  }

  function selectDay(day: Date) {
    setSelectedDate(dateKey(day))
    if (day.getMonth() !== month.getMonth() || day.getFullYear() !== month.getFullYear()) {
      setMonth(new Date(day.getFullYear(), day.getMonth(), 1))
    }
  }

  function handleDayKeyDown(event: KeyboardEvent<HTMLButtonElement>, day: Date) {
    const weekday = (day.getDay() + 6) % 7
    const offsets: Record<string, number> = {
      ArrowLeft: -1,
      ArrowRight: 1,
      ArrowUp: -7,
      ArrowDown: 7,
      Home: -weekday,
      End: 6 - weekday,
    }
    const offset = offsets[event.key]
    if (offset === undefined) return
    event.preventDefault()
    const nextDay = new Date(day)
    nextDay.setDate(day.getDate() + offset)
    focusDateRef.current = dateKey(nextDay)
    selectDay(nextDay)
  }

  function openNew(eventType: CalendarEventType = 'medicine') {
    setMutationError('')
    setNotice('')
    setEditing(null)
    setDraft(newDraft(eventType, selectedDate))
  }

  function openEdit(event: CalendarEvent) {
    setMutationError('')
    setNotice('')
    setEditing(event)
    setDraft(editDraft(event))
  }

  function closeDialog() {
    setDraft(null)
    setEditing(null)
    setMutationError('')
  }

  function updateDraft<K extends keyof CalendarDraft>(field: K, value: CalendarDraft[K]) {
    setDraft((current) => {
      if (!current) return current
      const next = { ...current, [field]: value }
      if (field === 'event_type' && value !== 'medicine') {
        next.recurrence = 'once'
        next.repeat_days = []
        next.recurrence_end_date = ''
        next.patient_medicine_id = ''
        next.sourceSuggestion = null
        next.sourceVerified = false
      }
      if (field === 'recurrence' && value !== 'weekly') next.repeat_days = []
      if (field === 'recurrence' && value === 'once') next.recurrence_end_date = ''
      return next
    })
    setMutationError('')
  }

  function choosePatientMedicine(id: string) {
    const selected = medicines.find((medicine) => medicine.id.toString() === id)
    setDraft((current) => current && ({
      ...current,
      patient_medicine_id: id,
      title: selected?.name ?? current.title,
    }))
    setMutationError('')
  }

  function toggleRepeatDay(day: number, checked: boolean) {
    setDraft((current) => current && ({
      ...current,
      repeat_days: checked
        ? [...new Set([...current.repeat_days, day])].sort()
        : current.repeat_days.filter((value) => value !== day),
    }))
  }

  async function saveEvent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!draft || saving) return
    if (draft.sourceSuggestion && !draft.sourceVerified) {
      setMutationError('Review the full document and confirm before saving this reminder.')
      return
    }
    if (draft.sourceSuggestion && !draft.recurrence) {
      setMutationError('Choose the reminder repeat pattern yourself before saving.')
      return
    }
    if (draft.event_type === 'medicine' && draft.recurrence === 'weekly' && draft.repeat_days.length === 0) {
      setMutationError('Choose at least one weekday for a weekly reminder.')
      return
    }
    setSaving(true)
    setMutationError('')
    setNotice('')
    try {
      const values = eventInput(draft)
      if (editing) {
        await api.updateCalendarEvent(editing.id, { ...values, version: editing.version })
      } else {
        await api.createCalendarEvent(values)
      }
      setNotice(editing ? 'Calendar item updated.' : 'Calendar item saved.')
      setDraft(null)
      setEditing(null)
      setRetry((value) => value + 1)
    } catch (saveError) {
      setMutationError(errorMessage(saveError, 'The calendar item could not be saved.'))
    } finally {
      setSaving(false)
    }
  }

  async function deleteEvent(event: CalendarEvent) {
    if (!(await confirm({
      title: 'Delete calendar item?',
      message: `Remove “${event.title}” and its schedule from your calendar?`,
      confirmLabel: 'Delete item',
      tone: 'danger',
    }))) return
    setMutationError('')
    setNotice('')
    try {
      await api.deleteCalendarEvent(event.id, event.version)
      setNotice('Calendar item deleted.')
      setRetry((value) => value + 1)
    } catch (deleteError) {
      setMutationError(errorMessage(deleteError, 'The calendar item could not be deleted.'))
    }
  }

  async function toggleComplete(event: CalendarEvent, occurrenceDate: string, completed: boolean) {
    if (!completed && !(await confirm({
      title: 'Mark this calendar item complete?',
      message: event.event_type === 'medicine'
        ? `Mark “${event.title}” complete for ${formatCalendarDay(new Date(`${occurrenceDate}T12:00:00`))}? This records your calendar check only; it does not verify that a dose was taken or that the reminder matches a prescription.`
        : `Mark “${event.title}” complete for ${formatCalendarDay(new Date(`${occurrenceDate}T12:00:00`))}?`,
      confirmLabel: 'Mark complete',
    }))) return
    const key = completionKey(event.id, occurrenceDate)
    setBusyOccurrence(key)
    setMutationError('')
    setNotice('')
    try {
      await api.setCalendarOccurrence(event.id, occurrenceDate, !completed)
      setNotice(!completed ? 'Marked complete by you.' : 'Completion mark removed.')
      setRetry((value) => value + 1)
    } catch (completionError) {
      setMutationError(errorMessage(completionError, 'The completion status could not be saved.'))
    } finally {
      setBusyOccurrence('')
    }
  }

  async function enableBrowserNotifications() {
    if (typeof Notification === 'undefined') {
      setNotificationPermission('unsupported')
      setNotificationMessage('Browser notifications are not supported here. In-app reminders remain available.')
      return
    }
    if (Notification.permission === 'granted') {
      setNotificationPermission('granted')
      setNotificationMessage('Browser notifications are already enabled.')
      return
    }
    if (Notification.permission === 'denied') {
      setNotificationPermission('denied')
      setNotificationMessage('Browser notifications are blocked in your browser settings. In-app reminders remain available.')
      return
    }
    try {
      const permission = await Notification.requestPermission()
      setNotificationPermission(permission)
      setNotificationMessage(permission === 'granted'
        ? 'Browser notifications are enabled while MyCare is open.'
        : 'Browser notifications were not enabled. In-app reminders remain available.')
    } catch (permissionError) {
      setNotificationMessage(errorMessage(permissionError, 'Browser notifications could not be enabled.'))
    }
  }

  function handleDialogCancel(event: SyntheticEvent<HTMLDialogElement>) {
    event.preventDefault()
    closeDialog()
  }

  function handleDialogKeyDown(event: KeyboardEvent<HTMLDialogElement>) {
    if (event.key === 'Escape') {
      event.preventDefault()
      closeDialog()
    }
  }

  if (loading && !data) {
    return (
      <section className={`calendar-panel${expanded ? ' calendar-panel-expanded' : ''}`} aria-label="Calendar">
        {(onExpand || onReturnHome) && (
          <div className="calendar-quick-actions" aria-label="Calendar navigation">
            {onExpand && <button type="button" className="calendar-secondary-button" onClick={onExpand}>Expand calendar</button>}
            {onReturnHome && <button type="button" className="calendar-secondary-button" onClick={onReturnHome}>Return to overview</button>}
          </div>
        )}
        <LoadingSkeleton label="Loading your calendar" variant="rows" />
      </section>
    )
  }
  if (error && !data) {
    return (
      <section className={`calendar-panel${expanded ? ' calendar-panel-expanded' : ''}`} aria-label="Calendar">
        {(onExpand || onReturnHome) && (
          <div className="calendar-quick-actions" aria-label="Calendar navigation">
            {onExpand && <button type="button" className="calendar-secondary-button" onClick={onExpand}>Expand calendar</button>}
            {onReturnHome && <button type="button" className="calendar-secondary-button" onClick={onReturnHome}>Return to overview</button>}
          </div>
        )}
        <div className="calendar-error" role="alert">
          <p>{error}</p>
          <button type="button" className="calendar-secondary-button" onClick={() => setRetry((value) => value + 1)}>
            Retry
          </button>
        </div>
      </section>
    )
  }

  return (
    <section className={`calendar-panel${expanded ? ' calendar-panel-expanded' : ''}`} aria-label="Calendar">
      <header className="calendar-toolbar">
        <div>
          <p className="calendar-eyebrow">Your plans and personal reminders</p>
          <h2>{monthTitle(month)}</h2>
        </div>
        <div className="calendar-toolbar-actions">
          {onExpand && (
            <button type="button" className="calendar-secondary-button" onClick={onExpand}>
              Expand calendar
            </button>
          )}
          {onReturnHome && (
            <button type="button" className="calendar-secondary-button" onClick={onReturnHome}>
              Return to overview
            </button>
          )}
          <button type="button" className="calendar-secondary-button" onClick={() => openNew('medicine')}>
            Add reminder
          </button>
          <button type="button" className="calendar-icon-button" aria-label="Previous month" onClick={() => shiftMonth(-1)}>‹</button>
          <button type="button" className="calendar-secondary-button calendar-today-button" onClick={() => {
            const today = new Date()
            setMonth(new Date(today.getFullYear(), today.getMonth(), 1))
            setSelectedDate(localDateString(today))
          }}>Today</button>
          <button type="button" className="calendar-icon-button" aria-label="Next month" onClick={() => shiftMonth(1)}>›</button>
        </div>
      </header>

      <div className="calendar-quick-actions" aria-label="Add to calendar">
        <button type="button" className="calendar-text-button" onClick={() => openNew('appointment')}>Add planned appointment</button>
        <button type="button" className="calendar-text-button" onClick={() => openNew('task')}>Add to-do</button>
      </div>

      <p className="calendar-safety-note">
        Medicine reminders are schedules you enter yourself. MyCare does not verify them against prescriptions or tell you what to take.
      </p>

      <div className="calendar-layout" aria-busy={loading}>
        <div className="calendar-grid" role="grid" aria-label={monthTitle(month)}>
          <div className="calendar-week calendar-weekdays" role="row">
            {WEEKDAY_LABELS.map((day) => (
              <div className="calendar-weekday" role="columnheader" key={day}>{day}</div>
            ))}
          </div>
          {weeks.map((week) => (
            <div className="calendar-week" role="row" key={dateKey(week[0])}>
              {week.map((day) => {
                const key = dateKey(day)
                const dayEvents = (data?.events ?? []).filter((item) => eventOccursOn(item, day))
                const selected = key === selectedDate
                const inMonth = day.getMonth() === month.getMonth()
                return (
                  <div className="calendar-cell" role="gridcell" aria-selected={selected} key={key}>
                    <button
                      ref={(element) => {
                        if (element) dayButtonRefs.current.set(key, element)
                        else dayButtonRefs.current.delete(key)
                      }}
                      type="button"
                      tabIndex={selected ? 0 : -1}
                      aria-label={`${formatCalendarDay(day)}${dayEvents.length ? `, ${dayEvents.length} calendar ${dayEvents.length === 1 ? 'item' : 'items'}` : ''}`}
                      className={`calendar-day${selected ? ' calendar-day-selected' : ''}${inMonth ? '' : ' calendar-day-outside'}${key === localDateString() ? ' calendar-day-today' : ''}`}
                      onClick={() => selectDay(day)}
                      onKeyDown={(event) => handleDayKeyDown(event, day)}
                    >
                      <span className="calendar-day-number">{day.getDate()}</span>
                      {dayEvents.length > 0 && (
                        <span className="calendar-day-count">{dayEvents.length} {dayEvents.length === 1 ? 'item' : 'items'}</span>
                      )}
                    </button>
                  </div>
                )
              })}
            </div>
          ))}
        </div>

        <section className="calendar-agenda" aria-labelledby="calendar-agenda-title">
          <header className="calendar-agenda-heading">
            <div>
              <h3 id="calendar-agenda-title">{formatCalendarDay(selectedDay)}</h3>
              <p>{selectedEvents.length ? `${selectedEvents.length} scheduled ${selectedEvents.length === 1 ? 'item' : 'items'}` : 'Nothing scheduled'}</p>
            </div>
            <button type="button" className="calendar-icon-button" aria-label="Add item for selected day" onClick={() => openNew('task')}>+</button>
          </header>

          {loading && <LoadingSkeleton label="Refreshing calendar" variant="compact" />}
          {error && <p className="calendar-error-text" role="alert">{error}</p>}
          {mutationError && <p className="calendar-error-text" role="alert">{mutationError}</p>}
          {notice && <p className="calendar-success" role="status" aria-live="polite">{notice}</p>}
          {selectedEvents.length === 0 ? (
            <div className="calendar-empty">
              <p>No calendar items for this day.</p>
              <button type="button" className="calendar-text-button" onClick={() => openNew('task')}>Add an item</button>
            </div>
          ) : (
            <ul className="calendar-event-list">
              {selectedEvents.map((event) => {
                const key = completionKey(event.id, selectedDate)
                const completed = completionSet.has(key)
                const canComplete = selectedDate <= localDateString()
                return (
                  <li className={`calendar-event calendar-event-${event.event_type}${completed ? ' calendar-event-complete' : ''}`} key={event.id}>
                    <div className="calendar-event-main">
                      <span className={`calendar-event-kind calendar-event-kind-${event.event_type}`}>{eventKindLabel(event)}</span>
                      <strong>{event.title}</strong>
                      <span>{formatEventTime(event.start_time)}</span>
                      {event.recurrence !== 'once' && (
                        <small>
                          Repeats {event.recurrence === 'daily' ? 'daily' : `on ${event.repeat_days.map((day) => WEEKDAY_LABELS[day]).join(', ')}`}
                        </small>
                      )}
                      {event.notes && <p>{event.notes}</p>}
                      <small>{eventStatus(event, completed)}</small>
                    </div>
                    <div className="calendar-event-actions">
                      <label className="calendar-complete-control">
                        <input
                          type="checkbox"
                          checked={completed}
                          disabled={!canComplete || busyOccurrence === key}
                          aria-label={`${completed ? 'Unmark' : 'Mark'} ${event.title} complete on ${selectedDate}`}
                          onChange={() => void toggleComplete(event, selectedDate, completed)}
                        />
                        <span>{busyOccurrence === key ? 'Saving…' : 'Complete'}</span>
                      </label>
                      {!canComplete && <small>Future items cannot be marked complete.</small>}
                      <button type="button" className="calendar-text-button" onClick={() => openEdit(event)}>Edit</button>
                      <button type="button" className="calendar-delete-button" onClick={() => void deleteEvent(event)}>Delete</button>
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
        </section>
      </div>

      <section className="calendar-notification-settings" aria-labelledby="calendar-notifications-title">
        <div>
          <h3 id="calendar-notifications-title">Reminder alerts</h3>
          <p>In-app alerts appear while MyCare is open. Alarm sound is optional and works only while this app stays open. Browser alerts use a generic message; neither works after MyCare is closed.</p>
          {notificationMessage && <p role="status" aria-live="polite">{notificationMessage}</p>}
          {alarmSoundEnabled && <p role="status">Alarm sound is enabled for this session.</p>}
          {alarmSoundError && <p className="calendar-error-text" role="alert">{alarmSoundError}</p>}
          {alarmSoundActionError && <p className="calendar-error-text" role="alert">{alarmSoundActionError}</p>}
          {medicineError && <p className="calendar-error-text" role="alert">{medicineError} You can still enter a reminder name manually.</p>}
        </div>
        <div className="calendar-alert-actions">
          {onAlarmSoundChange && (
            <button
              type="button"
              className="calendar-secondary-button"
              onClick={() => {
                setAlarmSoundActionError('')
                void onAlarmSoundChange(!alarmSoundEnabled).catch((soundError: unknown) => {
                  setAlarmSoundActionError(errorMessage(soundError, 'Alarm sound could not be changed.'))
                })
              }}
            >
              {alarmSoundEnabled ? 'Disable alarm sound' : 'Enable alarm sound'}
            </button>
          )}
          {notificationPermission === 'granted' ? (
            <span className="calendar-notification-enabled">Browser alerts enabled</span>
          ) : notificationPermission === 'denied' ? (
            <span className="calendar-notification-enabled">Blocked in browser settings</span>
          ) : notificationPermission === 'unsupported' ? (
            <span className="calendar-notification-enabled">Not supported by this browser</span>
          ) : (
            <button type="button" className="calendar-secondary-button" onClick={() => void enableBrowserNotifications()}>
              Enable browser alerts
            </button>
          )}
        </div>
      </section>

      <dialog
        ref={dialogRef}
        className="calendar-dialog"
        aria-labelledby="calendar-dialog-title"
        onCancel={handleDialogCancel}
        onKeyDown={handleDialogKeyDown}
      >
        {draft && (
          <form onSubmit={(event) => void saveEvent(event)}>
            <header className="calendar-dialog-heading">
              <p className="calendar-eyebrow">{editing ? 'Update your schedule' : 'Add to your calendar'}</p>
              <h2 id="calendar-dialog-title">{editing ? 'Edit calendar item' : 'New calendar item'}</h2>
            </header>
            <label className="calendar-field">
              Type
              <select
                value={draft.event_type}
                onChange={(event) => updateDraft('event_type', event.currentTarget.value as CalendarEventType)}
              >
                <option value="medicine">Medicine reminder</option>
                <option value="appointment">Planned appointment</option>
                <option value="task">To-do</option>
              </select>
            </label>
            {draft.event_type === 'medicine' && (
              <>
                {!draft.sourceSuggestion && (
                  <label className="calendar-field">
                    Link to a medicine you entered (optional)
                    <select value={draft.patient_medicine_id} onChange={(event) => choosePatientMedicine(event.currentTarget.value)}>
                      <option value="">Enter a medicine name</option>
                      {medicines.map((medicine) => (
                        <option value={medicine.id} key={medicine.id} disabled={!medicine.still_taking}>
                          {medicine.name}{medicine.still_taking ? '' : ' (marked not taking)'}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                <label className="calendar-field">
                  Medicine name for this reminder
                  <input
                    required
                    maxLength={160}
                    value={draft.title}
                    disabled={Boolean(draft.patient_medicine_id)}
                    readOnly={Boolean(draft.sourceSuggestion)}
                    onChange={(event) => updateDraft('title', event.currentTarget.value)}
                  />
                </label>
                <p className="calendar-field-help">
                  Suggested time and repetition come from the quoted text when explicit. Verify or edit them; date is always your choice.
                </p>
                {draft.sourceSuggestion && (
                  <aside className="calendar-source-review" aria-label="Source instruction verification">
                    <h3>Review the original instruction</h3>
                    <blockquote>“{draft.sourceSuggestion.instruction_quote}”</blockquote>
                    <a
                      href={`${api.documentFileUrl(draft.sourceSuggestion.source.document_id)}#page=${draft.sourceSuggestion.source.page_no}`}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Open {draft.sourceSuggestion.source.document_title}, page {draft.sourceSuggestion.source.page_no}
                    </a>
                    <p>
                      {draft.sourceSuggestion.timing_quote
                        ? `Timing quoted: “${draft.sourceSuggestion.timing_quote}”. `
                        : 'No exact clock time was found. Choose one from the source. '}
                      {draft.sourceSuggestion.frequency_quote
                        ? `Frequency quoted: “${draft.sourceSuggestion.frequency_quote}”. `
                        : ''}
                      Verify or edit the suggestions. Choose the date yourself; use separate reminders for multiple times.
                    </p>
                    <label className="calendar-source-confirmation">
                      <input
                        type="checkbox"
                        checked={draft.sourceVerified}
                        onChange={(event) => updateDraft('sourceVerified', event.currentTarget.checked)}
                      />
                      I reviewed the full source and want to use this quote to set up a personal reminder.
                    </label>
                  </aside>
                )}
              </>
            )}
            {draft.event_type !== 'medicine' && (
              <label className="calendar-field">
                {draft.event_type === 'appointment' ? 'Appointment title' : 'To-do title'}
                <input
                  required
                  maxLength={160}
                  value={draft.title}
                  onChange={(event) => updateDraft('title', event.currentTarget.value)}
                />
              </label>
            )}
            <div className="calendar-form-grid">
              <label className="calendar-field">
                Date
                <input
                  required
                  type="date"
                  value={draft.start_date}
                  onChange={(event) => updateDraft('start_date', event.currentTarget.value)}
                />
              </label>
              <label className="calendar-field">
                Time {draft.event_type === 'medicine' ? '' : '(optional)'}
                <input
                  required={draft.event_type === 'medicine'}
                  type="time"
                  value={draft.start_time}
                  onChange={(event) => updateDraft('start_time', event.currentTarget.value)}
                />
              </label>
            </div>
            {draft.event_type === 'medicine' && (
              <>
                <label className="calendar-field">
                  Repeat
                  <select
                    required={Boolean(draft.sourceSuggestion)}
                    value={draft.recurrence}
                    onChange={(event) => updateDraft('recurrence', recurrenceValue(event.currentTarget.value))}
                  >
                    {draft.sourceSuggestion && <option value="" disabled>Choose a repeat pattern</option>}
                    <option value="once">One time</option>
                    <option value="daily">Daily</option>
                    <option value="weekly">Selected weekdays</option>
                  </select>
                </label>
                {draft.recurrence === 'weekly' && (
                  <fieldset className="calendar-weekday-fieldset">
                    <legend>Repeat on</legend>
                    <div>
                      {WEEKDAY_LABELS.map((day, index) => (
                        <label key={day}>
                          <input
                            type="checkbox"
                            checked={draft.repeat_days.includes(index)}
                            onChange={(event) => toggleRepeatDay(index, event.currentTarget.checked)}
                          />
                          {day}
                        </label>
                      ))}
                    </div>
                  </fieldset>
                )}
                {draft.recurrence !== 'once' && (
                  <label className="calendar-field">
                    Stop repeating after (optional)
                    <input
                      type="date"
                      min={draft.start_date}
                      value={draft.recurrence_end_date}
                      onChange={(event) => updateDraft('recurrence_end_date', event.currentTarget.value)}
                    />
                  </label>
                )}
              </>
            )}
            <label className="calendar-field">
              Notes (optional)
              <textarea
                rows={3}
                maxLength={2000}
                value={draft.notes}
                onChange={(event) => updateDraft('notes', event.currentTarget.value)}
              />
            </label>
            {mutationError && <p className="calendar-error-text" role="alert">{mutationError}</p>}
            <div className="calendar-dialog-actions">
              <button type="button" className="calendar-secondary-button" onClick={closeDialog}>Cancel</button>
              <button
                type="submit"
                className="calendar-primary-button"
                disabled={saving || Boolean(draft.sourceSuggestion && !draft.sourceVerified)}
              >
                {saving ? 'Saving…' : editing ? 'Save changes' : 'Save calendar item'}
              </button>
            </div>
          </form>
        )}
      </dialog>
    </section>
  )
}

