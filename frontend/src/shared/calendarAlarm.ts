let alarmContext: AudioContext | null = null

export async function enableCalendarAlarmSound(): Promise<void> {
  const AudioContextConstructor = window.AudioContext
  if (typeof AudioContextConstructor !== 'function') {
    throw new Error('Alarm sound is not supported by this browser. In-app reminders remain available.')
  }

  alarmContext ??= new AudioContextConstructor()
  try {
    if (alarmContext.state !== 'running') await alarmContext.resume()
  } catch {
    throw new Error('The browser blocked alarm sound. Try enabling it again after interacting with the page.')
  }
  if (alarmContext.state !== 'running') {
    throw new Error('The browser did not enable alarm sound. In-app reminders remain available.')
  }
}

export async function disableCalendarAlarmSound(): Promise<void> {
  if (alarmContext?.state === 'running') await alarmContext.suspend()
}

export function playCalendarAlarm(): boolean {
  const context = alarmContext
  if (!context || context.state !== 'running') return false

  const start = context.currentTime
  ;[880, 660, 880].forEach((frequency, index) => {
    const oscillator = context.createOscillator()
    const gain = context.createGain()
    const toneStart = start + index * 0.32
    oscillator.type = 'sine'
    oscillator.frequency.setValueAtTime(frequency, toneStart)
    gain.gain.setValueAtTime(0.0001, toneStart)
    gain.gain.exponentialRampToValueAtTime(0.16, toneStart + 0.025)
    gain.gain.exponentialRampToValueAtTime(0.0001, toneStart + 0.24)
    oscillator.connect(gain)
    gain.connect(context.destination)
    oscillator.start(toneStart)
    oscillator.stop(toneStart + 0.25)
  })
  return true
}
