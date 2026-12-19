import { useMemo, useRef, useState, type DragEvent, type FormEvent } from 'react'
import { AppShell } from '../components/AppShell'
import Icon from '../components/Icon'
import { Alert, Avatar, CountBadge, Verified } from '../components/ui'
import { api, ApiError } from '../lib/api'
import { ACCEPT, fileKind, formatSize, getDocument, MAX_BYTES } from '../lib/documents'
import { formatDate, fullName } from '../lib/format'
import { useApi } from '../lib/hooks'
import type { Case, DocumentItem, Folder, Page, SharedFile, SharedGroup } from '../lib/types'

type Selection = { kind: 'folder'; id: number } | { kind: 'shared' }

function flatten(folders: Folder[], depth = 0): { folder: Folder; depth: number }[] {
  return folders.flatMap((f) => [{ folder: f, depth }, ...flatten(f.children, depth + 1)])
}

const errorText = (err: unknown) =>
  err instanceof ApiError ? Object.values(err.fields)[0] || err.message : (err as Error).message

export default function Documents() {
  const [showHidden, setShowHidden] = useState(false)
  const folders = useApi<Folder[]>(`folders/${showHidden ? '?include_hidden=1' : ''}`)
  const all = useMemo(() => flatten(folders.data ?? []), [folders.data])
  const [picked, setPicked] = useState<Selection | null>(null)
  const selection: Selection | null = picked ?? (all[0] ? { kind: 'folder', id: all[0].folder.id } : null)
  const current = selection?.kind === 'folder' ? all.find((x) => x.folder.id === selection.id)?.folder : undefined
  const shared = useApi<SharedGroup[]>('documents/shared/')
  const newShared = (shared.data ?? []).reduce((n, g) => n + g.new_count, 0)
  const [newFolder, setNewFolder] = useState<string | null>(null)
  const [error, setError] = useState('')

  async function createFolder(e: FormEvent) {
    e.preventDefault()
    if (!newFolder?.trim()) return setNewFolder(null)
    try {
      const f = await api<Folder>('folders/', { method: 'POST', body: { name: newFolder.trim() } })
      setNewFolder(null)
      folders.reload()
      setPicked({ kind: 'folder', id: f.id })
    } catch (err) {
      setError(errorText(err))
    }
  }

  return (
    <AppShell bare>
      <div className="docs-shell">
        <aside className="docs-folders">
          <div className="docs-folders-head">
            <h2>Documents</h2>
            <button className="icon-button" onClick={() => setNewFolder('')} aria-label="New folder" title="New folder">
              <Icon name="plus" />
            </button>
          </div>
          {newFolder !== null && (
            <form className="inline-form" onSubmit={createFolder}>
              <input autoFocus value={newFolder} onChange={(e) => setNewFolder(e.target.value)} placeholder="Folder name" maxLength={120} />
              <button className="button button-navy button-small">Add</button>
            </form>
          )}
          <nav>
            {all.map(({ folder, depth }) => (
              <button
                key={folder.id}
                className={`docs-folder ${selection?.kind === 'folder' && selection.id === folder.id ? 'active' : ''} ${folder.hidden ? 'is-hidden' : ''}`}
                style={{ paddingLeft: 12 + depth * 16 }}
                onClick={() => setPicked({ kind: 'folder', id: folder.id })}
              >
                <Icon name="folder" size={16} />
                <span>{folder.name}</span>
                {folder.document_count > 0 && <small>{folder.document_count}</small>}
              </button>
            ))}
            <button className={`docs-folder shared ${selection?.kind === 'shared' ? 'active' : ''}`} onClick={() => setPicked({ kind: 'shared' })}>
              <Icon name="user" size={16} />
              <span>Shared with me</span>
              <CountBadge count={newShared} />
            </button>
          </nav>
          <button className="text-button docs-hidden-toggle" onClick={() => setShowHidden(!showHidden)}>
            {showHidden ? 'Hide hidden folders' : 'Show hidden folders'}
          </button>
        </aside>
        <main className="docs-main">
          {error && <Alert>{error}</Alert>}
          {selection?.kind === 'shared' ? (
            <SharedWithMe
              groups={shared.data}
              folders={all.map((x) => x.folder).filter((f) => !f.hidden)}
              onChanged={() => {
                shared.reload()
                folders.reload()
              }}
            />
          ) : current ? (
            <FolderView key={current.id} folder={current} folders={all.map((x) => x.folder)} onChanged={folders.reload} onError={setError} />
          ) : (
            <div className="loading">Loading…</div>
          )}
        </main>
      </div>
    </AppShell>
  )
}

function FolderView({ folder, folders, onChanged, onError }: { folder: Folder; folders: Folder[]; onChanged: () => void; onError: (e: string) => void }) {
  const files = useApi<DocumentItem[]>(`documents/?folder=${folder.id}`)
  const cases = useApi<Page<Case>>('cases/?status=accepted')
  const input = useRef<HTMLInputElement>(null)
  const [uploading, setUploading] = useState<string[]>([])
  const [renaming, setRenaming] = useState<string | null>(null)
  const [dragging, setDragging] = useState(false)

  async function upload(list: FileList | File[]) {
    onError('')
    for (const file of Array.from(list)) {
      if (file.size > MAX_BYTES) {
        onError(`${file.name} is larger than 10 MB.`)
        continue
      }
      setUploading((u) => [...u, file.name])
      const form = new FormData()
      form.append('file', file)
      form.append('folder_id', String(folder.id))
      try {
        await api('documents/', { method: 'POST', body: form })
      } catch (err) {
        onError(`${file.name}: ${errorText(err)}`)
      } finally {
        setUploading((u) => u.filter((n) => n !== file.name))
      }
    }
    files.reload()
    onChanged()
  }

  async function folderAction(kind: 'rename' | 'remove' | 'restore', name?: string) {
    try {
      if (kind === 'rename') await api(`folders/${folder.id}/`, { method: 'PATCH', body: { name } })
      if (kind === 'remove') await api(`folders/${folder.id}/`, { method: 'DELETE' })
      if (kind === 'restore') await api(`folders/${folder.id}/restore/`, { method: 'POST' })
      setRenaming(null)
      onChanged()
    } catch (err) {
      onError(errorText(err))
    }
  }

  function onDrop(e: DragEvent) {
    e.preventDefault()
    setDragging(false)
    if (e.dataTransfer.files.length) upload(e.dataTransfer.files)
  }

  const system = folder.folder_type?.is_system

  return (
    <section
      className={`docs-folder-view ${dragging ? 'dragging' : ''}`}
      onDragOver={(e) => {
        e.preventDefault()
        setDragging(true)
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={onDrop}
    >
      <header className="docs-head">
        <div>
          {renaming !== null ? (
            <form
              className="inline-form"
              onSubmit={(e) => {
                e.preventDefault()
                folderAction('rename', renaming)
              }}
            >
              <input autoFocus value={renaming} onChange={(e) => setRenaming(e.target.value)} maxLength={120} />
              <button className="button button-navy button-small">Save</button>
              <button type="button" className="text-button" onClick={() => setRenaming(null)}>Cancel</button>
            </form>
          ) : (
            <h1>{folder.name}</h1>
          )}
          <p className="muted">
            {folder.folder_type ? folder.folder_type.description : 'Your folder'}
            {folder.folder_type && folder.name !== folder.folder_type.name && ` · Ready-made folder “${folder.folder_type.name}”`}
          </p>
        </div>
        <div className="docs-head-actions">
          {folder.hidden ? (
            <button className="button button-outline button-small" onClick={() => folderAction('restore')}>Show again</button>
          ) : (
            <>
              <button className="text-button" onClick={() => setRenaming(folder.name)}>Rename</button>
              {!system && (
                <button className="text-button" onClick={() => folderAction('remove')}>
                  {folder.is_custom ? 'Delete' : 'Hide'}
                </button>
              )}
              <button className="button button-navy button-small" onClick={() => input.current?.click()}>
                <Icon name="upload" size={15} /> Upload
              </button>
            </>
          )}
          <input
            ref={input}
            type="file"
            multiple
            accept={ACCEPT}
            hidden
            onChange={(e) => {
              if (e.target.files) upload(e.target.files)
              e.target.value = ''
            }}
          />
        </div>
      </header>

      {uploading.map((n) => (
        <div className="doc-row uploading" key={n}>
          <Icon name="upload" /> <span>Uploading {n}…</span>
        </div>
      ))}
      {files.data?.length === 0 && uploading.length === 0 && (
        <div className="docs-empty">
          <Icon name="folder" size={30} />
          <p>No files here yet. Upload a document or drag it onto this page.</p>
          <small>PDF, Word, Excel, text or images, up to 10 MB each.</small>
        </div>
      )}
      {files.data?.map((d) => (
        <DocumentRow
          key={d.id}
          doc={d}
          folders={folders}
          cases={cases.data?.results ?? []}
          onChanged={() => {
            files.reload()
            onChanged()
          }}
          onError={onError}
        />
      ))}
    </section>
  )
}

type Mode = null | 'rename' | 'move' | 'share'

function DocumentRow({ doc, folders, cases, onChanged, onError }: { doc: DocumentItem; folders: Folder[]; cases: Case[]; onChanged: () => void; onError: (e: string) => void }) {
  const [mode, setMode] = useState<Mode>(null)
  const [value, setValue] = useState('')
  const [busy, setBusy] = useState(false)
  const openable = doc.content_type === 'application/pdf' || doc.content_type === 'image/jpeg' || doc.content_type === 'image/png'

  async function run(fn: () => Promise<unknown>) {
    setBusy(true)
    onError('')
    try {
      await fn()
      setMode(null)
      onChanged()
    } catch (err) {
      onError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  function start(m: Mode, initial = '') {
    setMode(mode === m ? null : m)
    setValue(initial)
  }

  return (
    <article className="doc-row">
      <div className="doc-icon"><Icon name="file" /></div>
      <div className="doc-info">
        <b>{doc.name}</b>
        <span className="muted">{fileKind(doc.content_type)} · {formatSize(doc.size_bytes)} · {formatDate(doc.created_at)}</span>
        {doc.shared_with.length > 0 && (
          <div className="doc-shares">
            {doc.shared_with.map((s) => (
              <span key={s.id}>
                Shared with {fullName(s.shared_with)} on “{s.case_subject}”
                <button className="text-button" disabled={busy} onClick={() => run(() => api(`documents/${doc.id}/shares/${s.id}/`, { method: 'DELETE' }))}>
                  Stop sharing
                </button>
              </span>
            ))}
          </div>
        )}
        {mode === 'rename' && (
          <form className="inline-form" onSubmit={(e) => { e.preventDefault(); run(() => api(`documents/${doc.id}/`, { method: 'PATCH', body: { name: value } })) }}>
            <input autoFocus value={value} onChange={(e) => setValue(e.target.value)} maxLength={200} />
            <button className="button button-navy button-small" disabled={busy}>Save</button>
          </form>
        )}
        {mode === 'move' && (
          <form className="inline-form" onSubmit={(e) => { e.preventDefault(); if (value) run(() => api(`documents/${doc.id}/`, { method: 'PATCH', body: { folder_id: Number(value) } })) }}>
            <select value={value} onChange={(e) => setValue(e.target.value)}>
              <option value="">Move to…</option>
              {folders.filter((f) => f.id !== doc.folder_id && !f.hidden).map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
            </select>
            <button className="button button-navy button-small" disabled={busy || !value}>Move</button>
          </form>
        )}
        {mode === 'share' && (
          cases.length === 0 ? (
            <p className="muted">You can share files on an active case. You have none right now.</p>
          ) : (
            <form className="inline-form" onSubmit={(e) => { e.preventDefault(); if (value) run(() => api(`documents/${doc.id}/shares/`, { method: 'POST', body: { case_id: Number(value) } })) }}>
              <select value={value} onChange={(e) => setValue(e.target.value)}>
                <option value="">Share on a case…</option>
                {cases.map((c) => <option key={c.id} value={c.id}>{c.subject}</option>)}
              </select>
              <button className="button button-navy button-small" disabled={busy || !value}>Share</button>
            </form>
          )
        )}
      </div>
      <div className="doc-actions">
        <button className="text-button" onClick={() => getDocument(doc.download_url, doc.name, openable).catch((e) => onError(errorText(e)))}>
          {openable ? 'Open' : 'Download'}
        </button>
        {openable && (
          <button className="icon-button" title="Download" aria-label="Download" onClick={() => getDocument(doc.download_url, doc.name).catch((e) => onError(errorText(e)))}>
            <Icon name="download" size={16} />
          </button>
        )}
        <button className="text-button" onClick={() => start('share')}>Share</button>
        <button className="text-button" onClick={() => start('rename', doc.name)}>Rename</button>
        <button className="text-button" onClick={() => start('move')}>Move</button>
        <button className="text-button danger" disabled={busy} onClick={() => run(() => api(`documents/${doc.id}/`, { method: 'DELETE' }))}>Delete</button>
      </div>
    </article>
  )
}

function SharedWithMe({ groups, folders, onChanged }: { groups: SharedGroup[] | null; folders: Folder[]; onChanged: () => void }) {
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  return (
    <section className="docs-folder-view">
      <header className="docs-head">
        <div>
          <h1>Shared with me</h1>
          <p className="muted">Files others shared with you on your cases, grouped by who sent them. Your own folders are separate.</p>
        </div>
      </header>
      {error && <Alert>{error}</Alert>}
      {notice && <Alert tone="success">{notice}</Alert>}
      {groups?.length === 0 && (
        <div className="docs-empty">
          <Icon name="user" size={30} />
          <p>Nothing shared with you yet.</p>
        </div>
      )}
      {groups?.map((g) => (
        <article key={g.person.id} className="shared-person">
          <header className="shared-person-head">
            <Avatar person={g.person} />
            <div className="shared-person-info">
              <h3>
                {fullName(g.person)}
                {g.new_count > 0 && <span className="new-tag">{g.new_count} new</span>}
              </h3>
              <PersonFacts g={g} />
            </div>
          </header>
          {g.cases.map((c) => (
            <div key={c.id} className="shared-case">
              <h4>Case: {c.subject}</h4>
              {c.documents.map((d) => (
                <SharedRow
                  key={d.id}
                  d={d}
                  from={g.person.first_name}
                  folders={folders}
                  onError={setError}
                  onDone={(msg) => {
                    setError('')
                    setNotice(msg)
                    onChanged()
                  }}
                />
              ))}
            </div>
          ))}
        </article>
      ))}
    </section>
  )
}

/** The same limited facts as the chat details panel. */
function PersonFacts({ g }: { g: SharedGroup }) {
  const d = g.details
  if (g.person.role === 'lawyer') {
    const place = [d.town, d.county].filter(Boolean).join(', ') || 'Kenya'
    return (
      <div className="shared-person-facts">
        <span>Advocate{d.is_verified && <> · <Verified /></>}</span>
        {d.specialities && d.specialities.length > 0 && <span>{d.specialities.join(', ')}</span>}
        <span>{place}</span>
      </div>
    )
  }
  const r = d.rating
  return (
    <div className="shared-person-facts">
      <span>Client</span>
      {r && r.count > 0 && <span>Rated {r.average?.toFixed(1)} by advocates ({r.count} review{r.count === 1 ? '' : 's'})</span>}
    </div>
  )
}

function SharedRow({ d, from, folders, onError, onDone }: { d: SharedFile; from: string; folders: Folder[]; onError: (e: string) => void; onDone: (msg: string) => void }) {
  const [saving, setSaving] = useState(false)
  const [folderId, setFolderId] = useState('')
  const [busy, setBusy] = useState(false)

  async function open() {
    try {
      await getDocument(d.download_url, d.name)
      if (d.is_new) onDone('')
    } catch (e) {
      onError(errorText(e))
    }
  }

  async function save(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    try {
      await api(`documents/${d.id}/save-copy/`, { method: 'POST', body: folderId ? { folder_id: Number(folderId) } : {} })
      const name = folders.find((f) => String(f.id) === folderId)?.name ?? 'Other'
      setSaving(false)
      onDone(`Saved a copy of ${d.name} to ${name}.`)
    } catch (err) {
      onError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={`doc-row ${d.is_new ? 'is-new' : ''}`}>
      <div className="doc-icon"><Icon name="file" /></div>
      <div className="doc-info">
        <b>{d.name}{d.is_new && <span className="new-tag">New</span>}</b>
        <span className="muted">{fileKind(d.content_type)} · {formatSize(d.size_bytes)} · Sent by {from} on {formatDate(d.shared_at)}</span>
        {saving && (
          <form className="inline-form" onSubmit={save}>
            <select value={folderId} onChange={(e) => setFolderId(e.target.value)}>
              <option value="">Choose a folder…</option>
              {folders.filter((f) => !f.folder_type?.is_system).map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
            </select>
            <button className="button button-navy button-small" disabled={busy || !folderId}>Save</button>
          </form>
        )}
      </div>
      <div className="doc-actions">
        <button className="text-button" onClick={open}>Download</button>
        <button className="text-button" onClick={() => setSaving(!saving)}>Save to my folders</button>
      </div>
    </div>
  )
}
