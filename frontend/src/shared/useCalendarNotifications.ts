import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from './api'
import type { CalendarEvent } from './api'
import { disableCalendarAlarmSound, enableCalendarAlarmSound, playCalendarAlarm } from './calendarAlarm'
import { completedOccurrences, completionKey, dueMedicineReminders, eventOccursOn } from './calendarDates'
import { localDateString } from './patientRecords'

function describeError(error: unknown): string {
  return error instanceof Error ? error.message : 'Calendar reminders could not be checked.'
}

type ReminderState = {
  userId: number
  titles: Array<{ key: string; title: string; startTime: string }>
  error: string
}

type AlarmSoundState = {
  session: object | null
  enabled: boolean
  error: string
}

export function useCalendarNotifications(userId: number | null) {
  const [state, setState] = useState<ReminderState | null>(null)
  const alarmSession = useMemo(() => ({ userId }), [userId])
  const [alarmSoundState, setAlarmSoundState] = useState<AlarmSoundState>({
    session: null,
    enabled: false,
    error: '',
  })
  const alarmSoundRef = useRef<{ userId: number | null; enabled: boolean }>({
    userId: null,
    enabled: false,
  })
  const seenOccurrences = useRef(new Set<string>())
  const alarmSoundEnabled = alarmSoundState.session === alarmSession && alarmSoundState.enabled
  const alarmSoundError = alarmSoundState.session === alarmSession ? alarmSoundState.error : ''

  useEffect(() => {
    if (userId === null) {
      seenOccurrences.current.clear()
      alarmSoundRef.current = { userId: null, enabled: false }
      return undefined
    }
    const activeUserId = userId

    let active = true
    let checking = false
    seenOccurrences.current.clear()

    async function checkForDueReminders() {
      if (checking) return
      checking = true
      try {
        const now = new Date()
        const today = localDateString(now)
        const calendar = await api.listCalendar(today, today)
        if (!active) return

        const completed = completedOccurrences(calendar.completions)
        const activeEvents = new Map<string, CalendarEvent>()
        calendar.events.forEach((event) => {
          const key = completionKey(event.id, today)
          if (event.event_type === 'medicine' && eventOccursOn(event, now) && !completed.has(key)) {
            activeEvents.set(key, event)
          }
        })
        const freshEvents = dueMedicineReminders(calendar.events, calendar.completions, now)
          .filter((event) => !seenOccurrences.current.has(completionKey(event.id, today)))
        if (freshEvents.length > 0) {
          freshEvents.forEach((event) => seenOccurrences.current.add(completionKey(event.id, today)))
          const alarmSound = alarmSoundRef.current
          if (alarmSound.userId === activeUserId && alarmSound.enabled) {
            try {
              if (!playCalendarAlarm()) throw new Error('Alarm sound is no longer available.')
            } catch {
              alarmSoundRef.current = { userId: activeUserId, enabled: false }
              setAlarmSoundState({
                session: alarmSession,
                enabled: false,
                error: 'Alarm sound was blocked. Enable it again while MyCare is open.',
              })
            }
          }
          setState((current) => {
            const existing = current?.userId === activeUserId
              ? current.titles.flatMap((reminder) => {
                const event = activeEvents.get(reminder.key)
                return event?.start_time === reminder.startTime
                  ? [{ ...reminder, title: event.title }]
                  : []
              })
              : []
            const fresh = freshEvents.map((event) => ({
              key: completionKey(event.id, today),
              title: event.title,
              startTime: event.start_time ?? '',
            }))
            return { userId: activeUserId, titles: [...existing, ...fresh], error: '' }
          })

          if (typeof Notification !== 'undefined' && Notification.permission === 'granted') {
            try {
              new Notification('MyCare reminder', {
                body: 'A personal reminder is due in your calendar.',
              })
            } catch (notificationError) {
              if (active) {
                setState((current) => ({
                  userId: activeUserId,
                  titles: current?.userId === activeUserId ? current.titles : [],
                  error: describeError(notificationError),
                }))
              }
            }
          }
        } else if (active) {
          setState((current) => {
            const titles = current?.userId === activeUserId
              ? current.titles.flatMap((reminder) => {
                const event = activeEvents.get(reminder.key)
                return event?.start_time === reminder.startTime
                  ? [{ ...reminder, title: event.title }]
                  : []
              })
              : []
            if (current?.userId === activeUserId && current.error === '' && titles.length === current.titles.length) {
              return current
            }
            return { userId: activeUserId, titles, error: '' }
          })
        }
      } catch (calendarError) {
        if (active) {
          setState((current) => {
            const message = describeError(calendarError)
            if (current?.userId === activeUserId && current.error === message) return current
            return {
              userId: activeUserId,
              titles: current?.userId === activeUserId ? current.titles : [],
              error: message,
            }
          })
        }
      } finally {
        checking = false
      }
    }

    void checkForDueReminders()
    const interval = window.setInterval(() => void checkForDueReminders(), 30_000)
    return () => {
      active = false
      window.clearInterval(interval)
    }
  }, [userId, alarmSession])

  async function changeAlarmSound(enabled: boolean): Promise<void> {
    if (userId === null) throw new Error('Sign in to enable calendar alarm sound.')
    if (enabled) await enableCalendarAlarmSound()
    else await disableCalendarAlarmSound()
    alarmSoundRef.current = { userId, enabled }
    setAlarmSoundState({ session: alarmSession, enabled, error: '' })
  }

  return {
    dueReminders: state?.userId === userId ? state.titles : [],
    reminderError: state?.userId === userId ? state.error : '',
    alarmSoundEnabled,
    alarmSoundError,
    changeAlarmSound,
    dismissReminders: () => setState((current) => current?.userId === userId
      ? { ...current, titles: [] }
      : current),
  }
}
