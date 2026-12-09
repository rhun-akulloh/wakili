import { useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import { FieldError } from './ui'

type Lookup =
  | { result: 'checking' }
  | { result: 'found'; name: string; status: string; practising_year: string }
  | { result: 'not_found' }
  | { result: 'unavailable'; detail?: string }

const lookups = new Map<string, Lookup>()

function nameTokens(name: string) {
  return new Set(name.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().match(/[a-z]+/g) ?? [])
}

/** True when every part of the typed name appears in the register name, in any order. */
function sameName(typed: string, register: string) {
  const want = nameTokens(typed)
  const have = nameTokens(register)
  return want.size > 0 && [...want].every((t) => have.has(t))
}

const PREFIX = 'P.105/'
const VALID = /^P\.105\/\d{1,6}\/(\d{2}|\d{4})$/
export const LSK_PORTAL = 'https://online.lsk.or.ke/'
const FIRST_YEAR = 1950

/** Years a lawyer can have been admitted in, newest first. Never later than this year. */
export function admissionYears(): number[] {
  const out: number[] = []
  for (let y = new Date().getFullYear(); y >= FIRST_YEAR; y--) out.push(y)
  return out
}

/** Splits a stored number like "P.105/1234/15" into its serial and 2-digit year. */
export function splitLskNumber(value: string): { serial: string; suffix: string } {
  const v = value.toUpperCase().replace(/\s+/g, '')
  const m = v.match(/^P\.?105\/?(\d*)\/?(\d*)$/)
  if (!m) return { serial: '', suffix: '' }
  return { serial: m[1].slice(0, 6), suffix: m[2].slice(-2) }
}

function joinLskNumber(serial: string, suffix: string) {
  return serial || suffix ? `${PREFIX}${serial}/${suffix}` : ''
}

/** Message for a number that will not pass, or '' when it looks right. */
export function lskNumberProblem(value: string): string {
  const v = value.trim()
  const { serial, suffix } = splitLskNumber(v)
  if (!serial) return 'Enter the serial number from your admission number.'
  if (suffix.length !== 2) return 'Choose the year you were admitted, or type the 2-digit year.'
  if (!VALID.test(v)) return 'Use the form P.105/1234/15.'
  return ''
}

export function YearSelect({
  value,
  onChange,
  error,
  disabled = false,
}: {
  value: number | null
  onChange: (year: number | null) => void
  error?: string
  disabled?: boolean
}) {
  return (
    <label>
      Year admitted
      <select required value={value ?? ''} disabled={disabled} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}>
        <option value="">Select year</option>
        {admissionYears().map((y) => <option key={y} value={y}>{y}</option>)}
      </select>
      <FieldError text={error} />
    </label>
  )
}

/**
 * The admission number as three parts: a fixed "P.105/", the serial the lawyer types, and the
 * 2-digit year, which is filled in from the admission year they chose. The year part can still
 * be edited, in case it differs.
 */
export default function LskNumberField({
  value,
  onChange,
  year,
  error,
  disabled = false,
  lockedNote,
  expectedName,
}: {
  value: string
  onChange: (value: string) => void
  year: number | null
  error?: string
  disabled?: boolean
  lockedNote?: string
  /** The lawyer's name, to warn when the number belongs to someone else. */
  expectedName?: string
}) {
  const [touched, setTouched] = useState(false)
  const [lookup, setLookup] = useState<Lookup | null>(null)
  const { serial, suffix } = splitLskNumber(value)
  const local = touched ? lskNumberProblem(value) : ''
  const shown = error || local

  // Keep the year part in step with the chosen admission year. When the year has not changed
  // (first render of a saved profile), only fill the year part if it is empty, so what was
  // saved is kept.
  const prevYear = useRef(year)
  useEffect(() => {
    const changed = prevYear.current !== year
    prevYear.current = year
    const yy = year ? String(year).slice(-2) : ''
    if (disabled || !yy || yy === suffix) return
    if (!changed && suffix) return
    onChange(joinLskNumber(serial, yy))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [year])

  // Once the lawyer has left the field, look a complete number up on the LSK register and say
  // what it found. This never blocks the form: the full check still runs after signup.
  useEffect(() => {
    if (disabled || !touched || lskNumberProblem(value)) {
      setLookup(null)
      return
    }
    const known = lookups.get(value)
    if (known) return setLookup(known)
    let cancelled = false
    const timer = window.setTimeout(async () => {
      setLookup({ result: 'checking' })
      let found: Lookup
      try {
        found = await api<Lookup>('lawyers/lsk-lookup/', { method: 'POST', auth: false, body: { lsk_number: value } })
      } catch {
        found = { result: 'unavailable' }
      }
      if (found.result !== 'unavailable') lookups.set(value, found)
      if (!cancelled) setLookup(found)
    }, 500)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [value, touched, disabled])

  function setSerial(raw: string) {
    // A whole number pasted into the serial box is split into its parts.
    if (raw.includes('/')) {
      const parts = splitLskNumber(raw.includes('105') ? raw : PREFIX + raw)
      return onChange(joinLskNumber(parts.serial, parts.suffix || suffix))
    }
    onChange(joinLskNumber(raw.replace(/\D/g, '').slice(0, 6), suffix))
  }

  return (
    <div className="lsk-field">
      <span className="lsk-label">LSK admission number</span>
      <div className={`lsk-input ${disabled ? 'is-disabled' : ''} ${shown ? 'is-invalid' : ''}`} onBlur={() => setTouched(true)}>
        <span className="lsk-fixed" aria-hidden="true">P.105 /</span>
        <input
          aria-label="Admission number serial"
          inputMode="numeric"
          autoComplete="off"
          placeholder="1234"
          value={serial}
          disabled={disabled}
          onChange={(e) => setSerial(e.target.value)}
        />
        <span className="lsk-fixed" aria-hidden="true">/</span>
        <input
          className="lsk-year"
          aria-label="Admission number year"
          inputMode="numeric"
          autoComplete="off"
          placeholder="YY"
          value={suffix}
          disabled={disabled}
          onChange={(e) => onChange(joinLskNumber(serial, e.target.value.replace(/\D/g, '').slice(0, 2)))}
        />
      </div>
      {disabled && lockedNote ? (
        <span className="field-hint">{lockedNote}</span>
      ) : shown ? (
        <FieldError text={shown} />
      ) : lookup ? (
        <LookupNote lookup={lookup} expectedName={expectedName} />
      ) : (
        <span className="field-hint lsk-hint">
          Type the serial only. It is on your certificate of admission, and next to your name on the{' '}
          <a href={LSK_PORTAL} target="_blank" rel="noreferrer">LSK portal</a>.
        </span>
      )}
    </div>
  )
}

function LookupNote({ lookup, expectedName }: { lookup: Lookup; expectedName?: string }) {
  if (lookup.result === 'checking') return <span className="field-hint lsk-hint lsk-checking" role="status">Looking it up on the LSK register…</span>
  if (lookup.result === 'unavailable')
    return <span className="field-hint lsk-hint" role="status">The LSK register could not be reached just now. We will check your number after you sign up.</span>
  if (lookup.result === 'not_found')
    return <span className="field-error lsk-hint" role="status">This number is not on the LSK register. Check the serial and the year.</span>
  const otherName = expectedName && expectedName.trim().split(/\s+/).length > 1 && !sameName(expectedName, lookup.name)
  const active = lookup.status.toLowerCase() === 'active'
  if (otherName)
    return <span className="field-error lsk-hint" role="status">The LSK register lists this number under {lookup.name}. If that is not you, check the serial and the year.</span>
  return (
    <span className={`field-hint lsk-hint ${active ? 'lsk-found' : ''}`} role="status">
      {active ? '✓ ' : ''}Found on the LSK register: {lookup.name}, {lookup.status}{lookup.practising_year ? ` for ${lookup.practising_year}` : ''}.
    </span>
  )
}
