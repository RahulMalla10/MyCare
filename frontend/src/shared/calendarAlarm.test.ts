import { afterEach, describe, expect, it, vi } from 'vitest'
import { disableCalendarAlarmSound, enableCalendarAlarmSound, playCalendarAlarm } from './calendarAlarm'

const audioContextDescriptor = Object.getOwnPropertyDescriptor(window, 'AudioContext')

afterEach(() => {
  if (audioContextDescriptor) Object.defineProperty(window, 'AudioContext', audioContextDescriptor)
  else Reflect.deleteProperty(window, 'AudioContext')
})

describe('calendar alarm sound', () => {
  it('enables browser audio and plays a short three-tone alert', async () => {
    const oscillators: Array<{
      frequency: { setValueAtTime: ReturnType<typeof vi.fn> }
      connect: ReturnType<typeof vi.fn>
      start: ReturnType<typeof vi.fn>
      stop: ReturnType<typeof vi.fn>
    }> = []
    const resume = vi.fn(async () => undefined)
    const suspend = vi.fn(async () => undefined)

    class FakeAudioContext {
      currentTime = 1
      state: AudioContextState = 'suspended'
      destination = {}
      createOscillator() {
        const oscillator = {
          frequency: { setValueAtTime: vi.fn() },
          connect: vi.fn(),
          start: vi.fn(),
          stop: vi.fn(),
        }
        oscillators.push(oscillator)
        return oscillator
      }
      createGain() {
        return {
          gain: { setValueAtTime: vi.fn(), exponentialRampToValueAtTime: vi.fn() },
          connect: vi.fn(),
        }
      }
      async resume() {
        this.state = 'running'
        await resume()
      }
      async suspend() {
        this.state = 'suspended'
        await suspend()
      }
    }
    Object.defineProperty(window, 'AudioContext', {
      configurable: true,
      value: FakeAudioContext,
    })

    await enableCalendarAlarmSound()

    expect(resume).toHaveBeenCalledOnce()
    expect(playCalendarAlarm()).toBe(true)
    expect(oscillators).toHaveLength(3)
    expect(oscillators.map((oscillator) => oscillator.frequency.setValueAtTime.mock.calls[0][0]))
      .toEqual([880, 660, 880])

    await disableCalendarAlarmSound()
    expect(suspend).toHaveBeenCalledOnce()
    expect(playCalendarAlarm()).toBe(false)
  })
})
