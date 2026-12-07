export function fullName(p: { first_name: string; last_name: string }) {
  return `${p.first_name} ${p.last_name}`.trim()
}

export function initials(p: { first_name: string; last_name: string }) {
  return `${p.first_name[0] ?? ''}${p.last_name[0] ?? ''}`.toUpperCase()
}

export function formatDate(iso: string | null) {
  if (!iso) return ''
  return new Date(iso).toLocaleDateString('en-KE', { day: 'numeric', month: 'short', year: 'numeric' })
}

export function formatTime(iso: string) {
  return new Date(iso).toLocaleTimeString('en-KE', { hour: '2-digit', minute: '2-digit' })
}

export const STATUS_LABEL: Record<string, string> = {
  pending: 'Request sent',
  accepted: 'Active case',
  declined: 'Declined',
  cancelled: 'Cancelled',
  completed: 'Completed',
}
