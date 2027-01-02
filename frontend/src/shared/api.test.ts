import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from './api'

afterEach(() => {
  vi.unstubAllGlobals()
})

function streamResponse(chunks: string[]): Response {
  const encoder = new TextEncoder()
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      chunks.forEach((chunk) => controller.enqueue(encoder.encode(chunk)))
      controller.close()
    },
  })
  return new Response(body, {
    status: 200,
    headers: { 'Content-Type': 'text/event-stream' },
  })
}

describe('document-analysis progress stream', () => {
  it('reads progress and results across streamed chunks', async () => {
    const fetchMock = vi.fn().mockResolvedValue(streamResponse([
      'data: {"type":"progress","stage":"reading_chunks","current":0,',
      '"total":2}\n\ndata: {"type":"result","data":{"documents_scanned":1,',
      '"pages_scanned":2,"results":[],"incomplete_documents":[],"unverified_result_count":0}}\n\n',
    ]))
    vi.stubGlobal('fetch', fetchMock)
    const onProgress = vi.fn()

    const result = await api.analyzePatientDocuments(onProgress)

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/patient-records/analyze-documents/progress',
      expect.objectContaining({
        method: 'POST',
        credentials: 'include',
        headers: { 'X-MyCare-Request': '1' },
      }),
    )
    expect(onProgress).toHaveBeenCalledWith({
      stage: 'reading_chunks',
      current: 0,
      total: 2,
    })
    expect(result.pages_scanned).toBe(2)
  })

  it('surfaces errors sent by the backend', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      streamResponse(['data: {"type":"error","message":"Local model unavailable"}\n\n']),
    ))

    await expect(api.analyzePatientDocuments()).rejects.toThrow('Local model unavailable')
  })
})
