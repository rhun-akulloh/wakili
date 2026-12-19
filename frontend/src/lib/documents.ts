// Files are never public: every download goes through the API with the sign-in token.
import { API_URL, ApiError, refreshAccess, tokens } from './api'

export const ACCEPT = '.pdf,.doc,.docx,.xls,.xlsx,.txt,.jpg,.jpeg,.png,.heic'
export const MAX_BYTES = 10 * 1024 * 1024

export function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function fileKind(contentType: string) {
  if (contentType === 'application/pdf') return 'PDF'
  if (contentType.startsWith('image/')) return 'Image'
  if (contentType.includes('word')) return 'Word'
  if (contentType.includes('sheet') || contentType.includes('excel')) return 'Excel'
  return 'Text'
}

async function fetchFile(url: string, retried = false): Promise<Blob> {
  const full = url.startsWith('http') ? url : new URL(url, API_URL).toString()
  const res = await fetch(full, { headers: tokens.access ? { Authorization: `Bearer ${tokens.access}` } : {} })
  if (res.status === 401 && !retried && (await refreshAccess())) return fetchFile(url, true)
  if (!res.ok) throw new ApiError(res.status, res.status === 404 ? { detail: 'This file is no longer available.' } : null)
  return res.blob()
}

/** Download a file, or open PDFs and images in a new tab when `open` is true. */
export async function getDocument(url: string, name: string, open = false) {
  const tab = open ? window.open('', '_blank') : null
  try {
    const blob = await fetchFile(url)
    const link = URL.createObjectURL(blob)
    if (tab) {
      tab.location.href = link
    } else {
      const a = document.createElement('a')
      a.href = link
      a.download = name
      document.body.appendChild(a)
      a.click()
      a.remove()
    }
    setTimeout(() => URL.revokeObjectURL(link), 60_000)
  } catch (err) {
    tab?.close()
    throw err
  }
}
