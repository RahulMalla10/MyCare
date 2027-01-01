import { api } from './api'
import type { Confirm } from './confirmationContext'

export type DocumentUploadResult = {
  filename: string
  message: string
  success: boolean
  documentId?: number
  extractionStatus?: string
  extractionError?: string | null
}

export async function uploadDocumentsWithConfirmation(
  files: File[],
  confirm: Confirm,
  onResults: (results: DocumentUploadResult[]) => void,
): Promise<void> {
  const results: DocumentUploadResult[] = []
  for (const file of files) {
    try {
      const uploaded = await api.uploadDocument(file)
      if (uploaded.already_present) {
        const replace = await confirm({
          title: 'This document is already in your library',
          message: `Replace “${uploaded.original_filename}” with the selected file? Its extracted pages and reviewed facts will be replaced.`,
          confirmLabel: 'Replace',
          cancelLabel: "Don't upload",
          tone: 'danger',
        })
        if (!replace) {
          results.push({
            filename: file.name,
            message: 'Skipped; the existing document was kept.',
            success: true,
          })
          onResults([...results])
          continue
        }
        const replaced = await api.replaceDocumentFile(uploaded.id, file)
        results.push({
          filename: file.name,
          message: 'Replaced the existing document.',
          success: true,
          documentId: replaced.id,
          extractionStatus: replaced.extraction_status,
          extractionError: replaced.extraction_error,
        })
      } else {
        results.push({
          filename: file.name,
          message: 'Uploaded.',
          success: true,
          documentId: uploaded.id,
          extractionStatus: uploaded.extraction_status,
          extractionError: uploaded.extraction_error,
        })
      }
    } catch (error) {
      results.push({
        filename: file.name,
        message: error instanceof Error ? error.message : 'This file could not be uploaded.',
        success: false,
      })
    }
    onResults([...results])
  }
}
