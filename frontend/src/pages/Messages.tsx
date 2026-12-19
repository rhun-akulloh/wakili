import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useApi } from '../lib/hooks'
import { useMessages } from '../lib/useMessages'
import { useNotifications, useReloadOnNotification } from '../lib/notifications'
import NotificationBell from '../components/NotificationBell'
import { formatDate, formatTime, fullName, STATUS_LABEL } from '../lib/format'
import type { Case, CaseDocument, DocumentItem, Message, MessageFile, Page, User } from '../lib/types'
import { ACCEPT, fileKind, formatSize, getDocument, MAX_BYTES } from '../lib/documents'
import Icon from '../components/Icon'
import { Alert, Avatar, CountBadge, Verified } from '../components/ui'
import { AppShell } from '../components/AppShell'

export default function Messages() {
  const { id } = useParams()
  const { user } = useAuth()
  const { data: c, error, setData, reload } = useApi<Case>(id ? `cases/${id}/` : null)
  const { data: all, reload: reloadAll } = useApi<Page<Case>>('cases/?ordering=recent')
  const { items, latest, markRead } = useNotifications()
  useReloadOnNotification(reloadAll)

  // A request was accepted, declined, cancelled or completed while this case is open: show it.
  useEffect(() => {
    if (id && latest && latest.case === Number(id) && latest.kind !== 'message') reload()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [latest])

  // Opening a case clears its notifications and its unread count in the list.
  useEffect(() => {
    if (id && items.some((n) => n.case === Number(id) && !n.read_at)) markRead({ case: Number(id) })
  }, [id, items, markRead])
  useEffect(() => {
    if (id) reloadAll()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  if (!user) return null

  const lawyer = user.role === 'lawyer'
  const convos = (all?.results ?? []).filter((x) => x.status === 'accepted' || x.status === 'completed' || x.id === Number(id))

  return (
    <AppShell bare>
      <div className={`message-shell ${id ? 'has-chat' : ''}`}>
        <aside className="conversations">
          <h2>Messages</h2>
          {all && convos.length === 0 && (
            <p className="no-convos">Conversations open once {lawyer ? 'you accept a request' : 'an advocate accepts your request'}.</p>
          )}
          {convos.map((x) => (
            <ConversationRow key={x.id} c={x} me={user.id} lawyer={lawyer} active={x.id === Number(id)} />
          ))}
        </aside>
        {!id ? (
          <main className="chat chat-empty">
            <div>
              <Icon name="message" size={28} />
              <h3>Your conversations</h3>
              <p>Pick a person on the left to open your chat with them.</p>
            </div>
          </main>
        ) : error ? (
          <main className="chat"><div className="loading">{error}</div></main>
        ) : !c ? (
          <main className="chat"><div className="loading">Loading…</div></main>
        ) : (
          <>
            <CaseChat key={c.id} c={c} user={user} onChange={setData} />
            <ContactPanel c={c} lawyer={lawyer} />
          </>
        )}
      </div>
    </AppShell>
  )
}

function shortTime(iso: string) {
  const d = new Date(iso)
  return d.toDateString() === new Date().toDateString() ? formatTime(iso) : dayLabel(iso)
}

function ConversationRow({ c, me, lawyer, active }: { c: Case; me: number; lawyer: boolean; active: boolean }) {
  const other = lawyer ? c.client : c.lawyer
  const last = c.last_message
  const preview = last ? `${last.sender === me ? 'You: ' : ''}${last.body || '📎 File'}` : c.subject
  const unread = c.unread_messages > 0 && !active
  return (
    <Link to={`/messages/${c.id}`} className={`conversation ${active ? 'active' : ''} ${unread ? 'has-unread' : ''}`}>
      <Avatar person={other} />
      <div>
        <div className="conversation-top">
          <b>{fullName(other)}</b>
          <time>{shortTime(last?.created_at ?? c.updated_at)}</time>
        </div>
        <div className="conversation-bottom">
          <p>{preview}</p>
          {unread && <CountBadge count={c.unread_messages} />}
        </div>
      </div>
    </Link>
  )
}

/** Who you are talking to, and what the case is about. */
function ContactPanel({ c, lawyer }: { c: Case; lawyer: boolean }) {
  const other = lawyer ? c.client : c.lawyer
  const d = c.lawyer_details
  const place = d && ([d.town, d.county].filter(Boolean).join(', ') || 'Kenya')
  return (
    <aside className="contact-panel">
      <Avatar person={other} className="contact-avatar contact-avatar-large" />
      <h3>{fullName(other)}</h3>
      <p className="muted">{lawyer ? 'Client' : 'Advocate of the High Court of Kenya'}</p>
      {!lawyer && d?.is_verified && <Verified />}
      {!lawyer && d && (
        <dl>
          {d.specialities.length > 0 && (
            <>
              <dt>Specialities</dt>
              <dd>{d.specialities.join(', ')}</dd>
            </>
          )}
          <dt>Location</dt>
          <dd>{place}</dd>
          {d.admission_year && (
            <>
              <dt>Admitted to the bar</dt>
              <dd>{d.admission_year}</dd>
            </>
          )}
        </dl>
      )}
      {lawyer && c.client_rating && c.client_rating.count > 0 && (
        <dl>
          <dt>Rating from other advocates</dt>
          <dd>{c.client_rating.average?.toFixed(1)} from {c.client_rating.count} review{c.client_rating.count === 1 ? '' : 's'}</dd>
        </dl>
      )}
      <dl>
        <dt>Case</dt>
        <dd>{c.subject}</dd>
        <dt>Status</dt>
        <dd>{STATUS_LABEL[c.status]}{c.status_note ? ` · ${c.status_note}` : ''}</dd>
        <dt>Opened</dt>
        <dd>{formatDate(c.created_at)}</dd>
      </dl>
      <CaseFiles caseId={c.id} />
      {!lawyer && d && (
        <Link className="button button-outline button-small" to={`/lawyers/${d.profile_id}`}>View full profile</Link>
      )}
    </aside>
  )
}

const FILES_CHANGED = 'wakili:case-files-changed'

/** Files either side has shared on this case. */
function CaseFiles({ caseId }: { caseId: number }) {
  const { data, reload } = useApi<CaseDocument[]>(`cases/${caseId}/documents/`)
  useReloadOnNotification(reload)
  // Your own file messages don't notify you, so the chat says when one was sent.
  useEffect(() => {
    window.addEventListener(FILES_CHANGED, reload)
    return () => window.removeEventListener(FILES_CHANGED, reload)
  }, [reload])
  if (!data || data.length === 0) return null
  return (
    <div className="case-files">
      <h4>Files on this case</h4>
      {data.map((d) => (
        <button key={d.id} className="case-file" onClick={() => getDocument(d.download_url, d.name)} title={`Download ${d.name}`}>
          <Icon name="file" size={15} />
          <span>{d.name}</span>
          <small>{formatSize(d.size_bytes)}</small>
        </button>
      ))}
    </div>
  )
}

function FileCard({ file }: { file: MessageFile }) {
  const [error, setError] = useState('')
  if (!file.available || !file.download_url) {
    return <div className="file-card unavailable"><Icon name="file" size={18} /><div><b>{file.name}</b><small>File no longer shared</small></div></div>
  }
  const url = file.download_url
  return (
    <div className="file-card">
      <Icon name="file" size={18} />
      <div>
        <b>{file.name}</b>
        <small>{error || `${fileKind(file.content_type)} · ${formatSize(file.size_bytes)}`}</small>
      </div>
      <button type="button" aria-label={`Download ${file.name}`} title="Download" onClick={() => getDocument(url, file.name).catch((e) => setError((e as Error).message))}>
        <Icon name="download" size={16} />
      </button>
    </div>
  )
}

type Attachment = { file: File } | { doc: DocumentItem }

function DocumentPicker({ onPick, onClose }: { onPick: (d: DocumentItem) => void; onClose: () => void }) {
  const { data } = useApi<DocumentItem[]>('documents/')
  return (
    <div className="doc-picker">
      <div className="doc-picker-head">
        <b>Choose from Documents</b>
        <button type="button" className="icon-button" aria-label="Close" onClick={onClose}><Icon name="x" size={14} /></button>
      </div>
      {data?.length === 0 && <p className="muted">You have no documents yet.</p>}
      {data?.map((d) => (
        <button type="button" key={d.id} className="case-file" onClick={() => onPick(d)}>
          <Icon name="file" size={15} />
          <span>{d.name}</span>
          <small>{formatSize(d.size_bytes)}</small>
        </button>
      ))}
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
        <NotificationBell />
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
  // Within the last week: the weekday, like WhatsApp. Older: the full date.
  const startOfToday = new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime()
  if (d.getTime() >= startOfToday - 6 * 864e5) return d.toLocaleDateString('en-GB', { weekday: 'long' })
  return formatDate(iso)
}

function Thread({ c, user }: { c: Case; user: User }) {
  const open = c.status === 'accepted'
  const { messages, connected, send, markRead } = useMessages(c.id, true)
  const [draft, setDraft] = useState('')
  const [error, setError] = useState('')
  const [attachment, setAttachment] = useState<Attachment | null>(null)
  const [menu, setMenu] = useState<null | 'menu' | 'picker'>(null)
  const [sending, setSending] = useState(false)
  const fileInput = useRef<HTMLInputElement>(null)
  const body = useRef<HTMLDivElement>(null)
  // ?message=<id> (from a notification) opens the chat at that message.
  const [params] = useSearchParams()
  const target = Number(params.get('message')) || null
  const [highlight, setHighlight] = useState<number | null>(null)
  const jumped = useRef<number | null>(null)
  const stickToBottom = useRef(true)

  useEffect(() => {
    const el = body.current
    if (messages.some((m) => m.sender !== user.id && !m.read_at)) markRead()
    if (!el || messages.length === 0) return
    if (target && jumped.current !== target) {
      const node = el.querySelector<HTMLElement>(`[data-message="${target}"]`)
      if (node) {
        jumped.current = target
        stickToBottom.current = false
        // Scroll only the chat panel, not the whole page.
        const offset = node.getBoundingClientRect().top - el.getBoundingClientRect().top
        el.scrollTop += offset - el.clientHeight / 2 + node.offsetHeight / 2
        setHighlight(target)
        return
      }
    }
    // Follow new messages unless the reader has scrolled up (your own messages always scroll).
    if (stickToBottom.current || messages.at(-1)?.sender === user.id) {
      el.scrollTo({ top: el.scrollHeight, behavior: jumped.current ? 'smooth' : 'auto' })
    }
  }, [messages, user.id, markRead, target])

  useEffect(() => {
    if (!highlight) return
    const t = setTimeout(() => setHighlight(null), 4000)
    return () => clearTimeout(t)
  }, [highlight])

  async function submit(e?: FormEvent) {
    e?.preventDefault()
    const text = draft.trim()
    if (!text && !attachment) return
    if (sending) return
    const sentAttachment = attachment
    setDraft('')
    setAttachment(null)
    setError('')
    setSending(Boolean(sentAttachment))
    try {
      if (!sentAttachment) await send(text)
      else if ('file' in sentAttachment) await send(text, sentAttachment.file)
      else await send(text, { documentId: sentAttachment.doc.id })
      if (sentAttachment) window.dispatchEvent(new Event(FILES_CHANGED))
    } catch (err) {
      setDraft(text)
      setAttachment(sentAttachment)
      setError((err as Error).message)
    } finally {
      setSending(false)
    }
  }

  function pickFile(file: File | undefined) {
    setMenu(null)
    if (!file) return
    if (file.size > MAX_BYTES) return setError(`${file.name} is larger than 10 MB.`)
    setError('')
    setAttachment({ file })
  }

  const attachmentName = attachment ? ('file' in attachment ? attachment.file.name : attachment.doc.name) : ''

  const rows: (Message | string)[] = []
  const firstOfRun = new Set<number>()
  let lastDay = ''
  let lastSender: number | null = null
  for (const m of messages) {
    const day = dayLabel(m.created_at)
    if (day !== lastDay) {
      rows.push((lastDay = day))
      lastSender = null
    }
    if (m.sender !== lastSender) firstOfRun.add(m.id)
    lastSender = m.sender
    rows.push(m)
  }

  return (
    <>
      <div
        className="chat-body"
        ref={body}
        onScroll={(e) => {
          const el = e.currentTarget
          stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 120
        }}
      >
        {open && <span className={`live-dot ${connected ? 'on' : ''}`} style={{ alignSelf: 'flex-end', marginBottom: 12 }}>{connected ? 'Live' : 'Connecting…'}</span>}
        {messages.length === 0 && <div className="date-divider">No messages yet. Say hello.</div>}
        {rows.map((r) =>
          typeof r === 'string' ? (
            <div className="date-divider" key={r}>{r}</div>
          ) : (
            <div key={r.id} data-message={r.id} className={`bubble ${r.sender === user.id ? 'me' : 'them'} ${firstOfRun.has(r.id) ? 'first' : ''} ${highlight === r.id ? 'is-target' : ''}`}>
              {r.document && <FileCard file={r.document} />}
              {r.body && <p>{r.body}</p>}
              <span>{formatTime(r.created_at)}{r.sender === user.id && (r.read_at ? ' ✓✓' : ' ✓')}</span>
            </div>
          ),
        )}
        {error && <Alert>{error}</Alert>}
      </div>
      {open ? (
        <form className="composer" onSubmit={submit}>
          {attachment && (
            <div className="attachment-chip">
              <Icon name="paperclip" size={14} />
              <span>{attachmentName}</span>
              <button type="button" aria-label="Remove attachment" onClick={() => setAttachment(null)}><Icon name="x" size={13} /></button>
            </div>
          )}
          {menu && (
            <div className="attach-menu">
              {menu === 'menu' ? (
                <>
                  <button type="button" onClick={() => fileInput.current?.click()}><Icon name="upload" size={15} /> Upload from device</button>
                  <button type="button" onClick={() => setMenu('picker')}><Icon name="folder" size={15} /> Choose from Documents</button>
                </>
              ) : (
                <DocumentPicker onClose={() => setMenu(null)} onPick={(d) => { setAttachment({ doc: d }); setMenu(null) }} />
              )}
            </div>
          )}
          <button type="button" className="attach-button" aria-label="Attach a file" title="Attach a file" onClick={() => setMenu(menu ? null : 'menu')}>
            <Icon name="paperclip" size={19} />
          </button>
          <input ref={fileInput} type="file" accept={ACCEPT} hidden onChange={(e) => { pickFile(e.target.files?.[0]); e.target.value = '' }} />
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
            placeholder={attachment ? 'Add a note (optional)' : 'Write a private message...'}
            aria-label="Message"
          />
          <button className="send-button" aria-label="Send message" disabled={sending || (!draft.trim() && !attachment)}><Icon name="arrow" /></button>
        </form>
      ) : (
        <div className="composer-closed">This case is complete. Messages are kept for your records.</div>
      )}
    </>
  )
}
