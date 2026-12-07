import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useApi } from '../lib/hooks'
import { useMessages } from '../lib/useMessages'
import { formatDate, formatTime, fullName, STATUS_LABEL } from '../lib/format'
import type { Case, Message, Page, User } from '../lib/types'
import Icon from '../components/Icon'
import { Alert, Avatar, Logo, Verified } from '../components/ui'

export default function Messages() {
  const { id } = useParams()
  const { user } = useAuth()
  const { data: c, error, setData } = useApi<Case>(`cases/${id}/`)
  const { data: all } = useApi<Page<Case>>('cases/')
  if (!user) return null

  const lawyer = user.role === 'lawyer'
  const convos = (all?.results ?? []).filter((x) => x.status === 'accepted' || x.status === 'completed' || x.id === Number(id))

  return (
    <div className="message-shell">
      <aside className="conversations">
        <Logo />
        <Link className="back-dashboard" to="/dashboard">← Back to dashboard</Link>
        <h2>Messages</h2>
        {convos.length === 0 && <p className="no-convos">No conversations yet.</p>}
        {convos.map((x) => {
          const other = lawyer ? x.client : x.lawyer
          return (
            <Link key={x.id} to={`/messages/${x.id}`} className={`conversation ${x.id === Number(id) ? 'active' : ''}`}>
              <Avatar person={other} />
              <div>
                <b>{fullName(other)}</b>
                <p>{x.subject}</p>
              </div>
            </Link>
          )
        })}
      </aside>
      {error ? (
        <main className="chat"><div className="loading">{error}</div></main>
      ) : !c ? (
        <main className="chat"><div className="loading">Loading…</div></main>
      ) : (
        <CaseChat key={c.id} c={c} user={user} onChange={setData} />
      )}
    </div>
  )
}

function CaseChat({ c, user, onChange }: { c: Case; user: User; onChange: (c: Case) => void }) {
  const navigate = useNavigate()
  const lawyer = user.id === c.lawyer.id
  const other = lawyer ? c.client : c.lawyer
  const chatOpen = c.status === 'accepted' || c.status === 'completed'
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function act(path: string, body?: Record<string, unknown>, method = 'POST') {
    setBusy(true)
    setError('')
    try {
      const updated = await api<Case>(`cases/${c.id}/${path}`, { method, body })
      onChange(updated)
      return updated
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="chat">
      <header className="chat-head">
        <Avatar person={other} />
        <div>
          <h3>{fullName(other)} {!lawyer && <Verified />}</h3>
          <p>{c.subject} · {STATUS_LABEL[c.status]}</p>
        </div>
        {lawyer && c.status === 'accepted' && (
          <button
            className="button button-outline button-small"
            disabled={busy}
            onClick={async () => {
              if (await act('complete/')) navigate(`/cases/${c.id}/review`)
            }}
          >
            Complete case
          </button>
        )}
        {c.status === 'completed' && !c.my_review_submitted && (
          <Link className="button button-outline button-small" to={`/cases/${c.id}/review`}>Leave a review</Link>
        )}
      </header>
      <div>
        <div className="case-privacy">
          <Icon name="lock" size={15} /> Only you and {other.first_name} can see this conversation and case details.
        </div>
        {chatOpen && <StatusNote c={c} lawyer={lawyer} save={(note) => act('', { status_note: note }, 'PATCH')} />}
        {error && <div style={{ padding: '0 28px' }}><Alert>{error}</Alert></div>}
      </div>
      {chatOpen ? (
        <Thread c={c} user={user} />
      ) : (
        <>
          <div className="chat-body">
            <div className="case-panel">
              <span className="eyebrow gold">{STATUS_LABEL[c.status]} · {formatDate(c.created_at)}</span>
              <h2>{c.subject}</h2>
              <p>{c.description}</p>
              {c.decline_reason && <Alert>Reason given: {c.decline_reason}</Alert>}
              {c.status === 'pending' && <PendingActions lawyer={lawyer} c={c} busy={busy} act={act} />}
            </div>
          </div>
          <div className="composer-closed">
            {c.status === 'pending' ? (lawyer ? 'Accept the request to start messaging.' : 'Messaging opens once the advocate accepts your request.') : 'This request is closed.'}
          </div>
        </>
      )}
    </main>
  )
}

function PendingActions({ lawyer, c, busy, act }: { lawyer: boolean; c: Case; busy: boolean; act: (p: string, b?: Record<string, unknown>) => Promise<unknown> }) {
  const [declining, setDeclining] = useState(false)
  const [reason, setReason] = useState('')
  if (!lawyer)
    return (
      <div className="case-actions">
        <button className="button button-outline button-small" disabled={busy} onClick={() => act('cancel/')}>Cancel request</button>
      </div>
    )
  return (
    <>
      {c.client_rating && c.client_rating.count > 0 && (
        <p className="muted">Client rated {c.client_rating.average?.toFixed(1)} by {c.client_rating.count} other advocate(s).</p>
      )}
      {declining && <textarea placeholder="Reason (optional, shared with the client)" value={reason} onChange={(e) => setReason(e.target.value)} />}
      <div className="case-actions">
        {declining ? (
          <>
            <button className="button button-navy button-small" disabled={busy} onClick={() => act('decline/', { reason })}>Decline request</button>
            <button className="button button-outline button-small" onClick={() => setDeclining(false)}>Back</button>
          </>
        ) : (
          <>
            <button className="button button-gold button-small" disabled={busy} onClick={() => act('accept/')}>Accept</button>
            <button className="button button-outline button-small" onClick={() => setDeclining(true)}>Decline</button>
          </>
        )}
      </div>
    </>
  )
}

function StatusNote({ c, lawyer, save }: { c: Case; lawyer: boolean; save: (note: string) => Promise<unknown> }) {
  const [editing, setEditing] = useState(false)
  const [note, setNote] = useState(c.status_note)
  if (!lawyer && !c.status_note) return null
  if (editing)
    return (
      <div className="case-note">
        <form
          onSubmit={async (e) => {
            e.preventDefault()
            await save(note)
            setEditing(false)
          }}
        >
          <input autoFocus value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Filed at Milimani, hearing on 12 March" />
          <button className="button button-navy button-small">Save</button>
        </form>
      </div>
    )
  return (
    <div className="case-note">
      <span>Case status: <b>{c.status_note || 'No update yet'}</b></span>
      {lawyer && c.status === 'accepted' && (
        <button className="text-button" onClick={() => setEditing(true)}><u>Update</u></button>
      )}
    </div>
  )
}

function dayLabel(iso: string) {
  const d = new Date(iso)
  const today = new Date()
  const yesterday = new Date(Date.now() - 864e5)
  if (d.toDateString() === today.toDateString()) return 'Today'
  if (d.toDateString() === yesterday.toDateString()) return 'Yesterday'
  return formatDate(iso)
}

function Thread({ c, user }: { c: Case; user: User }) {
  const open = c.status === 'accepted'
  const { messages, connected, send, markRead } = useMessages(c.id, true)
  const [draft, setDraft] = useState('')
  const [error, setError] = useState('')
  const body = useRef<HTMLDivElement>(null)

  useEffect(() => {
    body.current?.scrollTo({ top: body.current.scrollHeight, behavior: 'smooth' })
    if (messages.some((m) => m.sender !== user.id && !m.read_at)) markRead()
  }, [messages, user.id, markRead])

  async function submit(e?: FormEvent) {
    e?.preventDefault()
    const text = draft.trim()
    if (!text) return
    setDraft('')
    setError('')
    try {
      await send(text)
    } catch (err) {
      setDraft(text)
      setError((err as Error).message)
    }
  }

  const rows: (Message | string)[] = []
  let lastDay = ''
  for (const m of messages) {
    const day = dayLabel(m.created_at)
    if (day !== lastDay) rows.push((lastDay = day))
    rows.push(m)
  }

  return (
    <>
      <div className="chat-body" ref={body}>
        {open && <span className={`live-dot ${connected ? 'on' : ''}`} style={{ alignSelf: 'flex-end', marginBottom: 12 }}>{connected ? 'Live' : 'Connecting…'}</span>}
        {messages.length === 0 && <div className="date-divider">No messages yet. Say hello.</div>}
        {rows.map((r) =>
          typeof r === 'string' ? (
            <div className="date-divider" key={r}>{r}</div>
          ) : (
            <div key={r.id} className={`bubble ${r.sender === user.id ? 'me' : 'them'}`}>
              <p style={{ whiteSpace: 'pre-line' }}>{r.body}</p>
              <span>{formatTime(r.created_at)}{r.sender === user.id && r.read_at ? ' · Read' : ''}</span>
            </div>
          ),
        )}
        {error && <Alert>{error}</Alert>}
      </div>
      {open ? (
        <form className="composer no-attach" onSubmit={submit}>
          <textarea
            rows={1}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                submit()
              }
            }}
            placeholder="Write a private message..."
            aria-label="Message"
          />
          <button className="send-button" aria-label="Send message" disabled={!draft.trim()}><Icon name="arrow" /></button>
        </form>
      ) : (
        <div className="composer-closed">This case is complete. Messages are kept for your records.</div>
      )}
    </>
  )
}
