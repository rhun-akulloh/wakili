import { Link, useNavigate } from 'react-router-dom'
import { fullName } from '../lib/format'
import type { Lawyer } from '../lib/types'
import Icon from './Icon'
import { Photo, Rating, Verified } from './ui'

const place = (l: Lawyer) => [l.town, l.county].filter(Boolean).join(', ') || 'Kenya'

export function LawyerCard({ lawyer }: { lawyer: Lawyer }) {
  const navigate = useNavigate()
  const [first, second] = lawyer.specialities
  return (
    <article className="lawyer-card" onClick={() => navigate(`/lawyers/${lawyer.id}`)}>
      <div className="lawyer-image">
        <Photo person={lawyer} alt={`${fullName(lawyer)}, advocate`} />
        <Verified />
      </div>
      <div className="lawyer-card-body">
        <div className="card-name-row">
          <h3>{fullName(lawyer)}</h3>
          <Icon name="arrow" size={16} />
        </div>
        <p className="muted">
          <Icon name="map" size={14} /> {lawyer.county || 'Kenya'}
          {lawyer.admission_year && ` · Admitted ${lawyer.admission_year}`}
        </p>
        <p className="specialty">{first?.name ?? 'General practice'}</p>
        {second && <p className="muted">{second.name}</p>}
        <div className="card-meta">
          <Rating value={lawyer.average_rating} reviews={lawyer.review_count} />
          <span>{lawyer.active_cases_count} active cases</span>
        </div>
      </div>
    </article>
  )
}

export function ResultCard({ lawyer }: { lawyer: Lawyer }) {
  const tags = [...lawyer.specialities, ...lawyer.practice_areas].filter((f, i, a) => a.findIndex((x) => x.id === f.id) === i)
  return (
    <article className="result-card">
      <div className="result-photo">
        <Photo person={lawyer} />
      </div>
      <div className="result-copy">
        <div className="result-title">
          <div>
            <h3>{fullName(lawyer)}</h3>
            <Verified />
          </div>
          <Rating value={lawyer.average_rating} reviews={lawyer.review_count} />
        </div>
        <p className="muted">
          <Icon name="map" size={14} /> {place(lawyer)}
          {lawyer.admission_year && ` · Admitted to the bar in ${lawyer.admission_year}`}
        </p>
        <div className="tags">
          {tags.slice(0, 4).map((t) => <span key={t.id}>{t.name}</span>)}
          {lawyer.offers_pro_bono && <span>Pro bono</span>}
        </div>
        {lawyer.bio && <p>{lawyer.bio.length > 160 ? `${lawyer.bio.slice(0, 160)}…` : lawyer.bio}</p>}
        <div className="result-foot">
          <span><b>{lawyer.active_cases_count}</b> active cases</span>
          <Link className="button button-outline" to={`/lawyers/${lawyer.id}`}>
            View profile <Icon name="arrow" size={16} />
          </Link>
        </div>
      </div>
    </article>
  )
}
