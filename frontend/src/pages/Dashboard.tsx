import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import NotificationBell from '../components/NotificationBell'
import { useReloadOnNotification } from '../lib/notifications'
import { api, ApiError } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useApi, useCounties, useLegalFields } from '../lib/hooks'
import { formatDate, fullName, STATUS_LABEL } from '../lib/format'
import type { Case, OwnLawyerProfile, Page, User } from '../lib/types'
import Icon, { type IconName } from '../components/Icon'
import { Alert, Avatar, FieldError, Logo, Photo } from '../components/ui'
import LskNumberField, { YearSelect } from '../components/LskNumberField'

type Tab = 'requests' | 'cases' | 'messages' | 'profile'

export default function Dashboard() {
  const { user } = useAuth()
  const [params, setParams] = useSearchParams()
  if (!user) return null
  const lawyer = user.role === 'lawyer'
  const tab = (params.get('tab') as Tab) || 'requests'
  const setTab = (t: Tab) => setParams(t === 'requests' ? {} : { tab: t })

  const hour = new Date().getHours()
  const greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'

  return (
    <div className="dashboard-shell">
      <Sidebar lawyer={lawyer} tab={tab} setTab={setTab} />
      <main className="dashboard-main">
        <div className="dashboard-top">
          <div>
            <span className="eyebrow gold">{lawyer ? 'Advocate portal' : 'Client account'}</span>
            <h1>{greeting}, {user.first_name}.</h1>
          </div>
          <div className="dashboard-top-actions">
            <NotificationBell />
            <button className="avatar-initials" onClick={() => setTab('profile')} aria-label="Your profile">
              <Photo person={user} />
            </button>
          </div>
        </div>
        {lawyer && <VerificationBanner />}
        {params.get('incomplete') && <Alert>Some of your sign-up details did not save. Please complete your profile below.</Alert>}
        <Stats lawyer={lawyer} />
        {tab === 'profile' ? (
          <ProfileTab user={user} />
        ) : tab === 'messages' ? (
          <MessagesTab lawyer={lawyer} />
        ) : (
          <MattersTab lawyer={lawyer} cases={tab === 'cases'} />
        )}
      </main>
    </div>
  )
}

/** Plain words for where a lawyer's verification stands, from the LSK register check. */
export function verificationMessage(p: OwnLawyerProfile): { tone: 'info' | 'error' | 'success'; text: string } {
  if (p.verification_status === 'verified') return { tone: 'success', text: 'You are verified on the LSK register and appear in search.' }
  if (p.verification_status === 'rejected')
    return { tone: 'error', text: p.rejection_reason || 'Your verification was not approved. Check your details on your profile.' }
  switch (p.lsk_check_result) {
    case 'queued':
    case 'running':
      return { tone: 'info', text: 'Checking your admission number on the LSK register now. This usually takes under a minute.' }
    case 'match':
      return { tone: 'info', text: 'Your number matches the LSK register. Our team will confirm it shortly.' }
    case 'not_found':
      return { tone: 'error', text: `We could not find ${p.lsk_number} on the LSK register. Check the number on your profile; saving a corrected number checks it again.` }
    case 'name_mismatch':
      return { tone: 'error', text: `The LSK register lists ${p.lsk_number} under a different name. If the number is wrong, correct it on your profile. Otherwise our team will review it.` }
    case 'inactive':
      return { tone: 'info', text: 'The LSK register shows no practising certificate for you this year. Our team will review your profile.' }
    case 'error':
      return { tone: 'info', text: 'We could not reach the LSK register just now, so our team will check your details by hand.' }
    case 'needs_review':
      return { tone: 'info', text: 'Our team will check your details against the LSK register. You will appear in search once approved.' }
    default:
      return p.lsk_number
        ? { tone: 'info', text: 'Your details are waiting to be checked against the LSK register.' }
        : { tone: 'info', text: 'Add your LSK admission number on your profile so we can verify you.' }
  }
}

const isChecking = (p: OwnLawyerProfile | null) => p?.lsk_check_result === 'queued' || p?.lsk_check_result === 'running'

/** Top-of-page status for lawyers. Follows the LSK check live while it runs. */
function VerificationBanner() {
  const { user, reload } = useAuth()
  const [p, setP] = useState<OwnLawyerProfile | null>(null)
  const [justVerified, setJustVerified] = useState(false)

  useEffect(() => {
    if (user?.verification_status === 'verified' && !justVerified) return
    let stop = false
    let timer = 0
    const load = async () => {
      try {
        const fresh = await api<OwnLawyerProfile>('lawyers/me/')
        if (stop) return
        setP(fresh)
        if (isChecking(fresh)) timer = window.setTimeout(load, 4000)
        else if (fresh.verification_status !== user?.verification_status) {
          if (fresh.verification_status === 'verified') setJustVerified(true)
          reload()
        }
      } catch {
        // the banner is a nicety; the profile page shows errors
      }
    }
    load()
    return () => {
      stop = true
      window.clearTimeout(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.verification_status, user?.id])

  if (!p) return null
  if (p.verification_status === 'verified' && !justVerified) return null
  const { tone, text } = verificationMessage(p)
  return <Alert tone={tone}>{text}</Alert>
}

function Sidebar({ lawyer, tab, setTab }: { lawyer: boolean; tab: Tab; setTab: (t: Tab) => void }) {
  const { signOut } = useAuth()
  const navigate = useNavigate()
  const items: [Tab, string, IconName][] = lawyer
    ? [['requests', 'Requests', 'briefcase'], ['cases', 'Cases', 'calendar'], ['messages', 'Messages', 'message'], ['profile', 'Profile', 'user']]
    : [['requests', 'Requests', 'briefcase'], ['messages', 'Messages', 'message'], ['profile', 'Profile', 'user']]
  return (
    <aside className="dashboard-sidebar">
      <Logo />
      <div className="side-role">{lawyer ? 'Advocate portal' : 'Client account'}</div>
      <nav>
        {items.map(([key, label, icon]) => (
          <button key={key} className={tab === key ? 'active' : ''} onClick={() => setTab(key)}>
            <Icon name={icon} />
            {label}
            <Icon name="chevron" size={14} />
          </button>
        ))}
        {!lawyer && (
          <button onClick={() => navigate('/lawyers')}>
            <Icon name="search" />
            Find an advocate
            <Icon name="chevron" size={14} />
          </button>
        )}
      </nav>
      <button className="side-logout" onClick={() => signOut().then(() => navigate('/'))}>Sign out</button>
    </aside>
  )
}

function Stats({ lawyer }: { lawyer: boolean }) {
  const pending = useApi<Page<Case>>('cases/?status=pending')
  const active = useApi<Page<Case>>('cases/?status=accepted')
  const done = useApi<Page<Case>>('cases/?status=completed')
  const items: [number | undefined, string][] = lawyer
    ? [[pending.data?.count, 'New requests'], [active.data?.count, 'Active cases'], [done.data?.count, 'Completed cases']]
    : [[pending.data?.count, 'Open requests'], [active.data?.count, 'Active cases'], [done.data?.count, 'Completed']]
  return (
    <div className="stat-grid">
      {items.map(([n, label]) => (
        <div className="stat-card" key={label}>
          <strong>{n ?? '–'}</strong>
          <span>{label}</span>
        </div>
      ))}
    </div>
  )
}

function statusClass(s: Case['status']) {
  return s === 'pending' ? 'status status-gold' : s === 'declined' ? 'status status-red' : s === 'cancelled' ? 'status status-grey' : 'status'
}

function MattersTab({ lawyer, cases }: { lawyer: boolean; cases: boolean }) {
  // Lawyers: "Requests" = pending, "Cases" = everything else. Clients see all matters together.
  const path = lawyer && !cases ? 'cases/?status=pending' : 'cases/'
  const { data, loading, reload } = useApi<Page<Case>>(path)
  useReloadOnNotification(reload)
  const list = data?.results.filter((c) => !(lawyer && cases && c.status === 'pending')) ?? []
  const navigate = useNavigate()
  const [busy, setBusy] = useState<number | null>(null)

  async function accept(c: Case) {
    setBusy(c.id)
    try {
      await api(`cases/${c.id}/accept/`, { method: 'POST' })
      navigate(`/messages/${c.id}`)
    } catch {
      reload()
    } finally {
      setBusy(null)
    }
  }

  return (
    <>
      <div className="dash-section-head">
        <div>
          <span className="eyebrow gold">{lawyer ? (cases ? 'Your caseload' : 'Needs your attention') : 'Your matters'}</span>
          <h2>{lawyer ? (cases ? 'Cases' : 'Incoming requests') : 'Requests & cases'}</h2>
        </div>
        {!lawyer && (
          <Link className="link-button" to="/lawyers">
            Find an advocate <Icon name="arrow" size={16} />
          </Link>
        )}
      </div>
      <div className="matter-list">
        {loading && <div className="empty">Loading…</div>}
        {!loading && list.length === 0 && (
          <div className="empty">
            {lawyer ? (cases ? 'No cases yet. Accepted requests appear here.' : 'No new requests right now.') : 'You have not sent any requests yet. Find an advocate to get started.'}
          </div>
        )}
        {list.map((c) => {
          const other = lawyer ? c.client : c.lawyer
          return (
            <article className="matter-card" key={c.id}>
              <div className="matter-icon"><Icon name="briefcase" /></div>
              <div className="matter-copy">
                <div className="matter-title">
                  <h3>{c.subject}</h3>
                  <span className={statusClass(c.status)}>{lawyer && c.status === 'pending' ? 'New request' : STATUS_LABEL[c.status]}</span>
                  {c.unread_messages > 0 && <span className="unread" title="Unread messages">{c.unread_messages}</span>}
                </div>
                <p>{lawyer ? 'From' : 'With'} <b>{fullName(other)}</b></p>
                <span className="muted"><Icon name="clock" size={14} /> {c.status === 'pending' ? 'Sent' : 'Updated'} {formatDate(c.updated_at)}</span>
              </div>
              <div className="matter-actions">
                {lawyer && c.status === 'pending' && (
                  <button className="button button-gold button-small" disabled={busy === c.id} onClick={() => accept(c)}>Accept</button>
                )}
                <Link className="button button-outline button-small" to={`/messages/${c.id}`}>
                  {c.status === 'pending' ? 'View request' : 'Open matter'}
                </Link>
              </div>
            </article>
          )
        })}
      </div>
      <div className="dashboard-note">
        <Icon name="lock" />
        <div>
          <b>Your matters stay private</b>
          <p>Only you and the person assigned to your case can see case details and messages.</p>
        </div>
      </div>
    </>
  )
}

function MessagesTab({ lawyer }: { lawyer: boolean }) {
  const { data, loading, reload } = useApi<Page<Case>>('cases/')
  useReloadOnNotification(reload)
  const navigate = useNavigate()
  const list = data?.results.filter((c) => c.status === 'accepted' || c.status === 'completed') ?? []
  return (
    <>
      <div className="dash-section-head">
        <div>
          <span className="eyebrow gold">Private conversations</span>
          <h2>Messages</h2>
        </div>
      </div>
      <div className="matter-list">
        {!loading && list.length === 0 && <div className="empty">Conversations open once {lawyer ? 'you accept a request' : 'an advocate accepts your request'}.</div>}
        {list.map((c) => {
          const other = lawyer ? c.client : c.lawyer
          return (
            <div className="message-preview" key={c.id} onClick={() => navigate(`/messages/${c.id}`)}>
              <Avatar person={other} />
              <div>
                <div className="message-row">
                  <h3>{fullName(other)}{c.unread_messages > 0 && <span className="unread" title="Unread messages">{c.unread_messages}</span>}</h3>
                  <span>{formatDate(c.updated_at)}</span>
                </div>
                <p>{c.subject} · {STATUS_LABEL[c.status]}</p>
              </div>
              <Icon name="chevron" size={16} />
            </div>
          )
        })}
      </div>
    </>
  )
}

function ProfileTab({ user }: { user: User }) {
  return (
    <>
      {user.role === 'lawyer' && <LawyerEditor />}
      <PersonalEditor user={user} />
    </>
  )
}

function PhotoPicker({ user }: { user: User }) {
  const { setUser } = useAuth()
  const [msg, setMsg] = useState('')
  async function upload(file: File) {
    setMsg('')
    if (file.size > 5 * 1024 * 1024) return setMsg('Photo must be 5 MB or smaller.')
    const data = new FormData()
    data.append('photo', file)
    try {
      setUser(await api<User>('me/', { method: 'PATCH', body: data }))
    } catch (err) {
      setMsg((err as Error).message)
    }
  }
  return (
    <div className="edit-photo">
      <div className="avatar-initials">
        <Photo person={user} />
      </div>
      <label className="button">
        {user.photo ? 'Change photo' : 'Upload photo'}
        <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
      </label>
      <FieldError text={msg} />
    </div>
  )
}

function PersonalEditor({ user }: { user: User }) {
  const { setUser } = useAuth()
  const [form, setForm] = useState({ first_name: user.first_name, last_name: user.last_name, phone_number: user.phone_number })
  const [msg, setMsg] = useState<{ tone: 'error' | 'success'; text: string } | null>(null)
  const lawyer = user.role === 'lawyer'

  async function save(e: FormEvent) {
    e.preventDefault()
    setMsg(null)
    try {
      setUser(await api<User>('me/', { method: 'PATCH', body: form }))
      setMsg({ tone: 'success', text: 'Details saved.' })
    } catch (err) {
      setMsg({ tone: 'error', text: (err as Error).message })
    }
  }

  return (
    <>
      <div className="dash-section-head" style={{ marginTop: lawyer ? 40 : 0 }}>
        <div>
          <span className="eyebrow gold">Account</span>
          <h2>Your details</h2>
        </div>
      </div>
      <form className={`profile-editor ${lawyer ? 'single' : ''}`} onSubmit={save}>
        {!lawyer && <PhotoPicker user={user} />}
        <div className="edit-fields">
          <div className="form-row">
            <label>First name<input value={form.first_name} onChange={(e) => setForm({ ...form, first_name: e.target.value })} /></label>
            <label>Last name<input value={form.last_name} onChange={(e) => setForm({ ...form, last_name: e.target.value })} /></label>
          </div>
          <div className="form-row">
            <label>Email<input value={user.email} disabled /></label>
            <label>Phone number<input type="tel" placeholder="+254 7XX XXX XXX" value={form.phone_number} onChange={(e) => setForm({ ...form, phone_number: e.target.value })} /></label>
          </div>
          {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
          <button className="button button-navy button-small">Save details</button>
        </div>
      </form>
    </>
  )
}

function LawyerEditor() {
  const { user, reload } = useAuth()
  const fields = useLegalFields()
  const counties = useCounties()
  const [p, setP] = useState<OwnLawyerProfile | null>(null)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [msg, setMsg] = useState<{ tone: 'error' | 'success'; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [requesting, setRequesting] = useState(false)
  const [verifyMsg, setVerifyMsg] = useState<{ tone: 'error' | 'success'; text: string } | null>(null)

  // While the LSK register check runs in the background, look again every few seconds.
  const checking = isChecking(p)
  useEffect(() => {
    if (!checking) return
    const timer = window.setTimeout(async () => {
      try {
        const fresh = await api<OwnLawyerProfile>('lawyers/me/')
        setP((cur) => (cur ? { ...cur, verification_status: fresh.verification_status, rejection_reason: fresh.rejection_reason, lsk_check_result: fresh.lsk_check_result, verified_at: fresh.verified_at } : fresh))
        if (fresh.verification_status !== 'pending') {
          setVerifyMsg(null)
          reload()
        }
      } catch {
        // try again on the next tick
      }
    }, 4000)
    return () => window.clearTimeout(timer)
  }, [checking, p?.lsk_check_result, reload])

  useEffect(() => {
    api<OwnLawyerProfile>('lawyers/me/').then(setP).catch((e) => setMsg({ tone: 'error', text: e.message }))
  }, [])

  if (!p || !user) return msg ? <Alert>{msg.text}</Alert> : <div className="empty">Loading profile…</div>
  const locked = p.verification_status === 'verified'
  const set = <K extends keyof OwnLawyerProfile>(k: K, v: OwnLawyerProfile[K]) => setP({ ...p, [k]: v })
  const toggle = (k: 'specialities' | 'practice_areas', id: number) => set(k, p[k].includes(id) ? p[k].filter((x) => x !== id) : [...p[k], id])

  /** Sends the form to the API and returns the saved profile. */
  async function persist(p: OwnLawyerProfile) {
    const body: Record<string, unknown> = {
      bio: p.bio,
      specialities: p.specialities,
      practice_areas: p.practice_areas,
      offers_pro_bono: p.offers_pro_bono,
      pro_bono_details: p.pro_bono_details,
      county: p.county,
      town: p.town,
      office_address: p.office_address,
    }
    if (!locked) Object.assign(body, { lsk_number: p.lsk_number, admission_year: p.admission_year })
    return api<OwnLawyerProfile>('lawyers/me/', { method: 'PATCH', body })
  }

  async function save(e?: FormEvent) {
    e?.preventDefault()
    if (!p) return
    setBusy(true)
    setErrors({})
    setMsg(null)
    try {
      setP(await persist(p))
      setMsg({ tone: 'success', text: 'Profile saved.' })
      reload()
    } catch (err) {
      if (err instanceof ApiError) setErrors(err.fields)
      setMsg({ tone: 'error', text: (err as Error).message })
    } finally {
      setBusy(false)
    }
  }

  /** Save the form first, so the LSK details checked are the ones on screen, then ask for review. */
  async function requestVerification() {
    if (!p) return
    setRequesting(true)
    setErrors({})
    setVerifyMsg(null)
    try {
      await persist(p)
      setP(await api<OwnLawyerProfile>('lawyers/me/request-verification/', { method: 'POST' }))
      setVerifyMsg({ tone: 'success', text: 'Verification requested. We are checking the LSK register and will email you the result.' })
      reload()
    } catch (err) {
      if (err instanceof ApiError) setErrors(err.fields)
      setVerifyMsg({ tone: 'error', text: (err as Error).message })
    } finally {
      setRequesting(false)
    }
  }

  const requestedOn = p.verification_requested_at ? new Date(p.verification_requested_at).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : null
  const verifyHint = verificationMessage(p).text

  const statusText = { verified: 'Verified with LSK', pending: 'Verification pending', rejected: 'Verification not approved' }[p.verification_status]

  return (
    <>
      <div className="dash-section-head">
        <div>
          <span className="eyebrow gold">Public profile</span>
          <h2>Edit your details</h2>
        </div>
        <button className="button button-navy button-small" disabled={busy} onClick={() => save()}>{busy ? 'Saving…' : 'Save changes'}</button>
      </div>
      <form className="profile-editor" onSubmit={save}>
        <PhotoPicker user={user} />
        <div className="edit-fields">
          <span className={`status verify-badge ${p.verification_status === 'pending' ? 'status-gold' : p.verification_status === 'rejected' ? 'status-red' : ''}`}>{statusText}</span>
          {p.rejection_reason && <Alert>{p.rejection_reason}</Alert>}
          {!locked && (
            <div className="verify-request">
              <p className="field-hint">{verifyHint}</p>
              <button type="button" className="button button-gold button-small" disabled={requesting || busy || checking} onClick={requestVerification}>
                {requesting ? 'Sending…' : checking ? 'Checking…' : requestedOn && p.verification_status === 'pending' ? 'Send a reminder' : 'Request verification'}
              </button>
              {verifyMsg && <Alert tone={verifyMsg.tone}>{verifyMsg.text}</Alert>}
            </div>
          )}
          <label>Professional summary<textarea value={p.bio} onChange={(e) => set('bio', e.target.value)} placeholder="Your experience, the courts you appear in, languages you speak…" /></label>
          <div className="form-row">
            <YearSelect
              value={p.admission_year}
              disabled={locked}
              error={errors.admission_year}
              onChange={(y) => set('admission_year', y)}
            />
            <LskNumberField
              value={p.lsk_number ?? ''}
              year={p.admission_year}
              expectedName={`${user.first_name} ${user.last_name}`}
              disabled={locked}
              lockedNote="Locked after verification."
              error={errors.lsk_number}
              onChange={(v) => { setP((cur) => (cur ? { ...cur, lsk_number: v } : cur)); if (errors.lsk_number) setErrors({ ...errors, lsk_number: '' }) }}
            />
          </div>
          <div className="form-row">
            <label>
              County
              <select value={p.county} onChange={(e) => set('county', e.target.value)}>
                <option value="">Select county</option>
                {counties.map((c) => <option key={c}>{c}</option>)}
              </select>
              <FieldError text={errors.county} />
            </label>
            <label>Town<input value={p.town} onChange={(e) => set('town', e.target.value)} /></label>
          </div>
          <label>Office address<input value={p.office_address} onChange={(e) => set('office_address', e.target.value)} /></label>
          <label>
            Specialities
            <div className="pick-list">
              {fields.map((f) => <button type="button" key={f.id} className={p.specialities.includes(f.id) ? 'on' : ''} onClick={() => toggle('specialities', f.id)}>{f.name}</button>)}
            </div>
            <FieldError text={errors.specialities} />
          </label>
          <label>
            Other areas of practice
            <div className="pick-list">
              {fields.map((f) => <button type="button" key={f.id} className={p.practice_areas.includes(f.id) ? 'on' : ''} onClick={() => toggle('practice_areas', f.id)}>{f.name}</button>)}
            </div>
          </label>
          <label className="check"><input type="checkbox" checked={p.offers_pro_bono} onChange={(e) => set('offers_pro_bono', e.target.checked)} /> I currently accept pro bono enquiries</label>
          {p.offers_pro_bono && <label>Pro bono details<textarea value={p.pro_bono_details} onChange={(e) => set('pro_bono_details', e.target.value)} placeholder="Which matters, and for whom?" /></label>}
          {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
        </div>
      </form>
    </>
  )
}
