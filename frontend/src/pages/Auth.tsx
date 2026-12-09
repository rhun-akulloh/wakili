import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { api, ApiError } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useLegalFields } from '../lib/hooks'
import type { Challenge, Role, User } from '../lib/types'
import Header from '../components/Header'
import Icon from '../components/Icon'
import LskNumberField, { lskNumberProblem, YearSelect } from '../components/LskNumberField'
import { Alert, FieldError } from '../components/ui'

const MAX_PHOTO = 5 * 1024 * 1024

export default function Auth({ register = false }: { register?: boolean }) {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const from = (useLocation().state as { from?: string } | null)?.from
  const { signIn, setUser } = useAuth()
  const fields = useLegalFields()

  const [role, setRole] = useState<Role>(params.get('role') === 'lawyer' ? 'lawyer' : 'client')
  const [form, setForm] = useState({ first_name: '', last_name: '', email: '', password: '' })
  const [bar, setBar] = useState<{ lsk_number: string; admission_year: number | null; field: string }>({ lsk_number: '', admission_year: null, field: '' })
  const [photo, setPhoto] = useState<File | null>(null)
  const [remember, setRemember] = useState(true)
  const [agreed, setAgreed] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [challenge, setChallenge] = useState<string | null>(null)

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value })
  const lawyerSignup = register && role === 'lawyer'

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError('')
    setErrors({})
    if (lawyerSignup) {
      const found: Record<string, string> = {}
      const lsk = lskNumberProblem(bar.lsk_number)
      if (lsk) found.lsk_number = lsk
      const year = bar.admission_year
      if (!year || year < 1950 || year > new Date().getFullYear()) found.admission_year = 'Choose the year you were admitted.'
      if (Object.keys(found).length) return setErrors(found)
    }
    setBusy(true)
    try {
      const res = register
        ? await api<Challenge>('auth/register/', {
            method: 'POST',
            auth: false,
            // Bar details go with the sign-up so a bad or taken LSK number is shown on this form.
            body: lawyerSignup
              ? { ...form, role, lsk_number: bar.lsk_number, admission_year: bar.admission_year }
              : { ...form, role },
          })
        : await api<Challenge>('auth/login/', { method: 'POST', auth: false, body: { email: form.email, password: form.password } })
      setChallenge(res.challenge_id)
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fields).length) setErrors(err.fields)
      else setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  /** After the code is accepted: save the lawyer's bar details and photo, then go on. */
  async function finish(access: string, refresh: string, user: User) {
    signIn(access, refresh, user, remember)
    let next = from ?? '/dashboard'
    if (register) {
      try {
        if (lawyerSignup) {
          await api('lawyers/me/', {
            method: 'PATCH',
            body: { specialities: bar.field ? [Number(bar.field)] : [] },
          })
        }
        if (photo) {
          const data = new FormData()
          data.append('photo', photo)
          setUser(await api<User>('me/', { method: 'PATCH', body: data }))
        }
      } catch {
        // Account exists; they can fix details on their profile.
        next = '/dashboard?tab=profile&incomplete=1'
      }
      if (!lawyerSignup && !from) next = '/lawyers'
    }
    navigate(next, { replace: true })
  }

  const heading = challenge ? 'Check your email.' : register ? 'Create your account.' : 'Welcome back.'
  const lead = challenge
    ? 'We sent a six-digit code to your email address. It expires in 10 minutes.'
    : register
      ? 'Choose how you will use Wakili, then tell us a little about yourself.'
      : 'Your secure account is one step away.'

  return (
    <div className="auth-shell">
      <Header dark />
      <main className="auth-main">
        <div className="auth-heading">
          <span className="eyebrow">{register ? 'Join Wakili' : 'Sign in · Two steps'}</span>
          <h1>{heading}</h1>
          <p>{lead}</p>
        </div>
        {challenge ? (
          <OtpCard challengeId={challenge} email={form.email} onBack={() => setChallenge(null)} onDone={finish} />
        ) : (
          <form className={`auth-card ${register ? 'auth-wide' : ''}`} onSubmit={submit}>
            {register && (
              <div className="role-toggle">
                <button type="button" className={role === 'client' ? 'active' : ''} onClick={() => setRole('client')}>I need a lawyer</button>
                <button type="button" className={role === 'lawyer' ? 'active' : ''} onClick={() => setRole('lawyer')}>I am an advocate</button>
              </div>
            )}
            {register && (
              <div className="form-row">
                <label>First name<input required placeholder="First name" value={form.first_name} onChange={set('first_name')} /><FieldError text={errors.first_name} /></label>
                <label>Last name<input required placeholder="Last name" value={form.last_name} onChange={set('last_name')} /><FieldError text={errors.last_name} /></label>
              </div>
            )}
            <label>Email address<input type="email" required autoComplete="email" placeholder="you@example.com" value={form.email} onChange={set('email')} /><FieldError text={errors.email} /></label>
            <label>
              Password
              <input type="password" required autoComplete={register ? 'new-password' : 'current-password'} placeholder={register ? 'At least 8 characters' : 'Your password'} value={form.password} onChange={set('password')} />
              <FieldError text={errors.password} />
            </label>
            {lawyerSignup && (
              <>
                <div className="form-row">
                  <YearSelect value={bar.admission_year} error={errors.admission_year} onChange={(y) => { setBar((b) => ({ ...b, admission_year: y })); if (errors.admission_year) setErrors({ ...errors, admission_year: '' }) }} />
                  <LskNumberField value={bar.lsk_number} year={bar.admission_year} expectedName={`${form.first_name} ${form.last_name}`} error={errors.lsk_number} onChange={(v) => { setBar((b) => ({ ...b, lsk_number: v })); if (errors.lsk_number) setErrors({ ...errors, lsk_number: '' }) }} />
                </div>
                <label>
                  Primary area of practice
                  <select required value={bar.field} onChange={(e) => setBar({ ...bar, field: e.target.value })}>
                    <option value="">Choose one</option>
                    {fields.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
                  </select>
                </label>
                <label className="upload">
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    onChange={(e) => {
                      const f = e.target.files?.[0] ?? null
                      if (f && f.size > MAX_PHOTO) return setErrors({ photo: 'Photo must be 5 MB or smaller.' })
                      setErrors({})
                      setPhoto(f)
                    }}
                  />
                  <Icon name="user" />
                  <span>
                    <b className={photo ? 'upload-chosen' : ''}>{photo ? photo.name : 'Upload a professional photo'}</b>
                    <small>JPG or PNG, up to 5MB</small>
                    <FieldError text={errors.photo} />
                  </span>
                </label>
              </>
            )}
            {register ? (
              <label className="check"><input type="checkbox" required checked={agreed} onChange={(e) => setAgreed(e.target.checked)} /> I agree to the terms and privacy policy</label>
            ) : (
              <label className="check"><input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} /> Keep me signed in</label>
            )}
            {error && <Alert>{error}</Alert>}
            <button className="button button-navy full" type="submit" disabled={busy}>
              {busy ? 'Please wait…' : register ? 'Continue to verification' : 'Continue'} <Icon name="arrow" size={16} />
            </button>
            <p className="auth-switch">
              {register ? 'Already have an account?' : 'New to Wakili?'}{' '}
              <Link to={register ? '/signin' : '/register'} state={from ? { from } : undefined} className="auth-link"><u>{register ? 'Sign in' : 'Create an account'}</u></Link>
            </p>
          </form>
        )}
      </main>
    </div>
  )
}

const LENGTH = 6

function OtpCard({
  challengeId,
  email,
  onDone,
  onBack,
}: {
  challengeId: string
  email: string
  onDone: (access: string, refresh: string, user: User) => Promise<void>
  onBack: () => void
}) {
  const [digits, setDigits] = useState<string[]>(Array(LENGTH).fill(''))
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')
  const [busy, setBusy] = useState(false)
  const [cooldown, setCooldown] = useState(60)
  const refs = useRef<(HTMLInputElement | null)[]>([])

  useEffect(() => {
    refs.current[0]?.focus()
  }, [])
  useEffect(() => {
    if (cooldown <= 0) return
    const t = setTimeout(() => setCooldown((c) => c - 1), 1000)
    return () => clearTimeout(t)
  }, [cooldown])

  function setDigit(i: number, v: string) {
    const clean = v.replace(/\D/g, '')
    if (clean.length > 1) {
      const next = clean.slice(0, LENGTH).split('')
      setDigits([...next, ...Array(LENGTH - next.length).fill('')])
      refs.current[Math.min(next.length, LENGTH - 1)]?.focus()
      return
    }
    const next = [...digits]
    next[i] = clean
    setDigits(next)
    if (clean && i < LENGTH - 1) refs.current[i + 1]?.focus()
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    const code = digits.join('')
    if (code.length !== LENGTH) return setError('Enter the 6-digit code.')
    setBusy(true)
    setError('')
    try {
      const res = await api<{ access: string; refresh: string; user: User }>('auth/otp/verify/', {
        method: 'POST',
        auth: false,
        body: { challenge_id: challengeId, code },
      })
      await onDone(res.access, res.refresh, res.user)
    } catch (err) {
      const data = err instanceof ApiError ? (err.data as { attempts_remaining?: number }) : null
      setError((err as Error).message + (data?.attempts_remaining !== undefined ? ` ${data.attempts_remaining} tries left.` : ''))
      setDigits(Array(LENGTH).fill(''))
      refs.current[0]?.focus()
      setBusy(false)
    }
  }

  async function resend() {
    setError('')
    setInfo('')
    try {
      await api('auth/otp/resend/', { method: 'POST', auth: false, body: { challenge_id: challengeId } })
      setInfo('A new code is on its way.')
      setCooldown(60)
    } catch (err) {
      const data = err instanceof ApiError ? (err.data as { retry_after?: number }) : null
      if (data?.retry_after) setCooldown(data.retry_after)
      setError((err as Error).message)
    }
  }

  return (
    <form className="auth-card otp-card" onSubmit={submit}>
      <button type="button" className="back-link" onClick={onBack}>← Back</button>
      <label>One-time code sent to {email}</label>
      <div className="otp-inputs">
        {digits.map((value, i) => (
          <input
            key={i}
            ref={(el) => {
              refs.current[i] = el
            }}
            value={value}
            maxLength={LENGTH}
            inputMode="numeric"
            autoComplete={i === 0 ? 'one-time-code' : 'off'}
            aria-label={`Digit ${i + 1}`}
            onChange={(e) => setDigit(i, e.target.value)}
            onKeyDown={(e) => e.key === 'Backspace' && !digits[i] && i > 0 && refs.current[i - 1]?.focus()}
          />
        ))}
      </div>
      {error && <Alert>{error}</Alert>}
      {info && <Alert tone="success">{info}</Alert>}
      <button className="button button-navy full" type="submit" disabled={busy}>{busy ? 'Checking…' : 'Verify and continue'}</button>
      <p className="auth-switch">
        Didn’t receive it?{' '}
        <button type="button" onClick={resend} disabled={cooldown > 0}>{cooldown > 0 ? `Resend in ${cooldown}s` : 'Resend code'}</button>
      </p>
      <div className="privacy-note"><Icon name="lock" size={16} /> We will never ask for this code by phone or message.</div>
    </form>
  )
}
