import type { CalendarEvent, CalendarOccurrence } from './api'
import { localDateString } from './patientRecords'

export const WEEKDAY_LABELS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

export function monthGridDays(month: Date): Date[] {
  const firstDay = new Date(month.getFullYear(), month.getMonth(), 1)
  const gridStart = new Date(firstDay)
  gridStart.setDate(firstDay.getDate() - ((firstDay.getDay() + 6) % 7))
  return Array.from({ length: 42 }, (_, index) => {
    const day = new Date(gridStart)
    day.setDate(gridStart.getDate() + index)
    return day
  })
}

export function dateKey(date: Date): string {
  return localDateString(date)
}

export function monthTitle(month: Date): string {
  return month.toLocaleDateString(undefined, { month: 'long', year: 'numeric' })
}

export function eventOccursOn(event: CalendarEvent, date: Date): boolean {
  const key = dateKey(date)
  if (key < event.start_date || (event.recurrence_end_date && key > event.recurrence_end_date)) return false
  if (event.recurrence === 'once') return key === event.start_date
  if (event.recurrence === 'daily') return true
  return event.repeat_days.includes((date.getDay() + 6) % 7)
}

export function completionKey(eventId: number, occurrenceDate: string): string {
  return `${eventId}:${occurrenceDate}`
}

export function completedOccurrences(completions: CalendarOccurrence[]): Set<string> {
  return new Set(completions.map(({ event_id, occurrence_date }) => completionKey(event_id, occurrence_date)))
}

export function dueMedicineReminders(events: CalendarEvent[], completions: CalendarOccurrence[], now: Date): CalendarEvent[] {
  const today = dateKey(now)
  const completed = completedOccurrences(completions)
  return events.filter((event) => {
    if (event.event_type !== 'medicine' || !event.start_time || !eventOccursOn(event, now)) return false
    if (completed.has(completionKey(event.id, today))) return false
    const [hours, minutes] = event.start_time.split(':').map(Number)
    if (
      !Number.isInteger(hours)
      || !Number.isInteger(minutes)
      || hours < 0
      || hours > 23
      || minutes < 0
      || minutes > 59
    ) return false
    const dueAt = new Date(now.getFullYear(), now.getMonth(), now.getDate(), hours, minutes)
    const elapsed = now.getTime() - dueAt.getTime()
    return elapsed >= 0 && elapsed < 60_000
  })
}

export function formatEventTime(value: string | null): string {
  if (!value) return 'Time not set'
  const [hours, minutes] = value.split(':').map(Number)
  if (!Number.isInteger(hours) || !Number.isInteger(minutes)) return value
  return new Date(2000, 0, 1, hours, minutes).toLocaleTimeString(undefined, {
    hour: 'numeric',
    minute: '2-digit',
  })
}

export function formatCalendarDay(date: Date): string {
  return date.toLocaleDateString(undefined, {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
    year: 'numeric',
  })
}

export function eventKindLabel(event: CalendarEvent): string {
  switch (event.event_type) {
    case 'medicine': return 'Medicine reminder'
    case 'appointment': return 'Planned appointment'
    case 'task': return 'To-do'
  }
}
