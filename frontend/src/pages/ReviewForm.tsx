import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useApi } from '../lib/hooks'
import { fullName } from '../lib/format'
import type { Case, Review } from '../lib/types'
import { AppShell } from '../components/AppShell'
import Icon from '../components/Icon'
import { Alert, Avatar, StarsText } from '../components/ui'

export default function ReviewForm() {
  const { id } = useParams()
  const { user } = useAuth()
  const { data: c, error: loadError } = useApi<Case>(`cases/${id}/`)
  const { data: reviews } = useApi<Review[]>(`cases/${id}/reviews/`)
  const [rating, setRating] = useState(0)
  const [comment, setComment] = useState('')
  const [submitted, setSubmitted] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  if (!user) return null
  const lawyer = c ? user.id === c.lawyer.id : false
  const other = c ? (lawyer ? c.client : c.lawyer) : null
  const mine = reviews?.find((r) => r.reviewer === user.id)
  const theirs = reviews?.find((r) => r.reviewer !== user.id)

  async function submit() {
    setBusy(true)
    setError('')
    try {
      await api(`cases/${id}/reviews/`, { method: 'POST', body: { rating, comment } })
      setSubmitted(true)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AppShell bare>
      <div className="review-page">
        <div className="review-main">
          <div className="review-form-head">
            <span className="eyebrow">Matter completed</span>
            <h1>Your experience matters.</h1>
            <p>{lawyer ? 'Your review helps other advocates know what to expect from a client.' : 'Your review helps another person choose counsel with confidence.'}</p>
          </div>
          <div className="review-form-card">
            {loadError && <Alert>{loadError}</Alert>}
            {c && other && (submitted || mine) ? (
              <div className="submitted">
                <div className="submitted-icon"><Icon name="check" size={28} /></div>
                <h2>Thank you for your review.</h2>
                <p>{mine ? <>You rated {other.first_name} <StarsText value={mine.rating} /></> : lawyer ? 'Your review has been saved.' : `It now appears on ${other.first_name}’s profile.`}</p>
                <Link className="button button-navy" to="/dashboard">Return to dashboard</Link>
              </div>
            ) : c && other ? (
              c.status !== 'completed' ? (
                <Alert tone="info">You can leave a review once the case is marked complete.</Alert>
              ) : (
                <>
                  <div className="reviewing">
                    <Avatar person={other} />
                    <div>
                      <span>Reviewing</span>
                      <h3>{fullName(other)}</h3>
                      <p>{c.subject}</p>
                    </div>
                  </div>
                  <label>How would you rate your experience?</label>
                  <div className="rating-buttons">
                    {[1, 2, 3, 4, 5].map((n) => (
                      <button type="button" key={n} className={n <= rating ? 'selected' : ''} onClick={() => setRating(n)} aria-label={`${n} stars`}>
                        <Icon name="star" size={28} />
                      </button>
                    ))}
                  </div>
                  <label>
                    Share your experience
                    <textarea value={comment} onChange={(e) => setComment(e.target.value)} placeholder={lawyer ? 'Was the client clear, responsive and respectful?' : 'What did the advocate do well? What should another client know?'} />
                  </label>
                  <p className="review-guidance"><Icon name="shield" size={17} /> Please do not include private case details, names or contact information.</p>
                  {error && <Alert>{error}</Alert>}
                  <button className="button button-navy full" disabled={!rating || busy} onClick={submit}>Submit verified review</button>
                </>
              )
            ) : (
              !loadError && <p className="muted">Loading…</p>
            )}
            {theirs && (
              <div className="review-received">
                <span className="eyebrow gold">{theirs.reviewer_name} reviewed you</span>
                <StarsText value={theirs.rating} />
                {theirs.comment && <p>“{theirs.comment}”</p>}
              </div>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  )
}
