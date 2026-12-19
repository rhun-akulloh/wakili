import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, ApiError } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useApi } from '../lib/hooks'
import { formatDate, fullName } from '../lib/format'
import { isPreview, type Case, type Lawyer, type LawyerListing, type LawyerPreview, type Page, type Review } from '../lib/types'
import { PageLayout } from '../components/AppShell'
import Icon from '../components/Icon'
import { Alert, Photo, Rating, Verified } from '../components/ui'

export default function LawyerProfile() {
  const { id } = useParams()
  const { user, loading: authLoading } = useAuth()
  const { data: listing, error, loading } = useApi<LawyerListing>(authLoading ? null : `lawyers/${id}/`)
  const { data: reviews } = useApi<Page<Review>>(user ? `lawyers/${id}/reviews/` : null)

  if (authLoading || loading) return <PageLayout><div className="loading">Loading…</div></PageLayout>
  if (error || !listing)
    return <PageLayout><div className="inner loading">{error ?? 'Advocate not found.'}</div></PageLayout>
  if (isPreview(listing)) return <ProfilePreview lawyer={listing} />
  const lawyer: Lawyer = listing

  const name = fullName(lawyer)
  const areas = lawyer.specialities.map((s) => s.name)
  const lead = [areas.slice(0, 2).join(' and '), lawyer.years_of_practice != null && `${lawyer.years_of_practice} years of practice`]
    .filter(Boolean)
    .join(' · ')
  const allAreas = [...lawyer.specialities, ...lawyer.practice_areas].filter((f, i, a) => a.findIndex((x) => x.id === f.id) === i)

  return (
    <PageLayout>
      <div className="profile-hero">
        <div className="inner profile-intro">
          <div className="profile-photo avatar-initials" style={{ fontSize: 60 }}>
            <Photo person={lawyer} alt={name} />
          </div>
          <div className="profile-summary">
            <div className="eyebrow gold">Advocate of the High Court of Kenya</div>
            <div className="profile-name">
              <h1>{name}</h1>
              <Verified />
            </div>
            <p className="profile-lead">
              {[lead || 'Advocate', [lawyer.town, lawyer.county].filter(Boolean).join(', ') || 'Kenya'].join(' · ')}
            </p>
            <div className="profile-stats">
              <div>
                <strong>{lawyer.average_rating ? lawyer.average_rating.toFixed(1) : '—'}</strong>
                <span><Rating value={lawyer.average_rating} reviews={lawyer.review_count} /></span>
              </div>
              <div>
                <strong>{lawyer.years_of_practice ?? '—'}</strong>
                <span>Years in practice</span>
              </div>
              <div>
                <strong>{lawyer.active_cases_count}</strong>
                <span>Active cases</span>
              </div>
              <div>
                <strong>{lawyer.admission_year ?? '—'}</strong>
                <span>Admitted to the bar</span>
              </div>
            </div>
          </div>
        </div>
      </div>
      <main className="inner profile-layout">
        <div className="profile-main">
          {lawyer.bio && (
            <section>
              <span className="eyebrow gold">About</span>
              <p style={{ whiteSpace: 'pre-line' }}>{lawyer.bio}</p>
            </section>
          )}
          <section>
            <h2>Areas of practice</h2>
            <div className="tags large">
              {allAreas.length ? allAreas.map((a) => <span key={a.id}>{a.name}</span>) : <span>General practice</span>}
            </div>
            {lawyer.offers_pro_bono && (
              <div className="pro-bono">
                <Icon name="shield" />
                <div>
                  <b>Pro bono services available</b>
                  <p>{lawyer.pro_bono_details || 'Takes on some qualifying matters free of charge.'}</p>
                </div>
              </div>
            )}
          </section>
          <section>
            <div className="row-heading">
              <div>
                <span className="eyebrow gold">Client reviews</span>
                <h2>What clients say</h2>
              </div>
              <div className="review-score">
                <strong>{lawyer.average_rating ? lawyer.average_rating.toFixed(1) : '—'}</strong>
                <span>{lawyer.review_count} verified review{lawyer.review_count === 1 ? '' : 's'}</span>
              </div>
            </div>
            {reviews?.results.length ? (
              reviews.results.map((r) => (
                <article className="review" key={r.id}>
                  <div className="review-top">
                    <b>{r.reviewer_name}</b>
                    <span>{formatDate(r.created_at)}</span>
                    <span className="stars">{'★'.repeat(r.rating)}</span>
                  </div>
                  {r.comment && <p>“{r.comment}”</p>}
                </article>
              ))
            ) : (
              <p className="muted">No reviews yet. Reviews appear after a completed matter.</p>
            )}
          </section>
        </div>
        <RequestCard lawyer={lawyer} />
      </main>
    </PageLayout>
  )
}

/** Signed-out visitors: who the advocate is and where, and a prompt to sign in for the rest. */
function ProfilePreview({ lawyer }: { lawyer: LawyerPreview }) {
  const name = fullName(lawyer)
  const from = `/lawyers/${lawyer.id}`
  const place = [lawyer.town, lawyer.county].filter(Boolean).join(', ') || 'Kenya'
  return (
    <PageLayout>
      <div className="profile-hero">
        <div className="inner profile-intro">
          <div className="profile-photo avatar-initials" style={{ fontSize: 60 }}>
            <Photo person={lawyer} alt={name} />
          </div>
          <div className="profile-summary">
            <div className="eyebrow gold">Advocate of the High Court of Kenya</div>
            <div className="profile-name">
              <h1>{name}</h1>
              {lawyer.is_verified && <Verified />}
            </div>
            <p className="profile-lead">
              {[lawyer.specialities.slice(0, 2).map((s) => s.name).join(' and ') || 'Advocate', place].join(' · ')}
            </p>
          </div>
        </div>
      </div>
      <main className="inner profile-layout">
        <div className="profile-main">
          <section>
            <h2>Specialities</h2>
            <div className="tags large">
              {lawyer.specialities.length ? lawyer.specialities.map((a) => <span key={a.id}>{a.name}</span>) : <span>General practice</span>}
            </div>
          </section>
        </div>
        <aside className="request-card">
          <span className="eyebrow gold">Private request</span>
          <h2>Sign in to request {lawyer.first_name}</h2>
          <p>Sign in to see {lawyer.first_name}’s full profile, reviews and office details, and to send a private request.</p>
          <Link className="button button-navy full" to="/signin" state={{ from }}>Sign in to request</Link>
          <Link className="button button-outline full" to="/register" state={{ from }} style={{ marginTop: 10 }}>Create an account</Link>
          <div className="practising">
            <Icon name="shield" size={16} />
            <span>Checked against the Law Society of Kenya register</span>
          </div>
        </aside>
      </main>
    </PageLayout>
  )
}

function RequestCard({ lawyer }: { lawyer: Lawyer }) {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [subject, setSubject] = useState('')
  const [description, setDescription] = useState('')
  const [field, setField] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState<Case | null>(null)
  const first = lawyer.first_name
  const areas = [...lawyer.specialities, ...lawyer.practice_areas].filter((f, i, a) => a.findIndex((x) => x.id === f.id) === i)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!user) return navigate('/signin', { state: { from: `/lawyers/${lawyer.id}` } })
    setBusy(true)
    setError('')
    try {
      setSent(
        await api<Case>('cases/', {
          method: 'POST',
          body: { lawyer_profile_id: lawyer.id, subject, description, legal_field: field ? Number(field) : null },
        }),
      )
    } catch (err) {
      setError(err instanceof ApiError ? Object.values(err.fields)[0] || err.message : (err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <aside className="request-card">
      <span className="eyebrow gold">Private request</span>
      <h2>Request this advocate</h2>
      <p>Describe your matter briefly. Your details stay private between you and {first}.</p>
      {user?.role === 'lawyer' ? (
        <Alert tone="info">Requests are sent from client accounts.</Alert>
      ) : (
        <form onSubmit={submit}>
          <label>
            Area of law
            <select value={field} onChange={(e) => setField(e.target.value)}>
              <option value="">Not sure</option>
              {areas.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
            </select>
          </label>
          <label>
            Subject
            <input required maxLength={200} value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="e.g. Transfer of family land" />
          </label>
          <label>
            Your matter
            <textarea required value={description} onChange={(e) => setDescription(e.target.value)} placeholder="e.g. I need help transferring family land after a parent’s death." />
          </label>
          {error && <Alert>{error}</Alert>}
          {sent ? (
            <>
              <button type="button" className="button button-navy full" disabled>
                <Icon name="check" /> Request sent
              </button>
              <div className="success-note">
                {first} will reply in your dashboard. <Link to={`/messages/${sent.id}`}><u>Track this request</u></Link>
              </div>
            </>
          ) : (
            <button className="button button-navy full" disabled={busy}>
              {user ? (busy ? 'Sending…' : 'Send private request') : 'Sign in to send request'}
            </button>
          )}
        </form>
      )}
      <div className="privacy-note">
        <Icon name="lock" size={16} />
        <span>Case details are visible only to you and the advocate.</span>
      </div>
      <div className="practising">
        <Icon name="shield" size={16} />
        <span>Checked against the Law Society of Kenya register</span>
      </div>
      {lawyer.office_address && (
        <div className="practising">
          <Icon name="map" size={16} />
          <span>{lawyer.office_address}</span>
        </div>
      )}
    </aside>
  )
}

