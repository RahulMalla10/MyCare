import { useEffect, useState } from 'react'
import { api } from './api'
import type { PatientRecords } from './api'

export function usePatientRecords() {
  const [records, setRecords] = useState<PatientRecords | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let active = true
    api.patientRecords()
      .then((result) => {
        if (active) {
          setRecords(result)
          setError('')
        }
      })
      .catch((loadError: unknown) => {
        if (active) {
          setError(loadError instanceof Error ? loadError.message : 'Your records could not be loaded.')
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [attempt])

  function retry() {
    setLoading(true)
    setError('')
    setAttempt((current) => current + 1)
  }

  return { records, loading, error, retry }
}
