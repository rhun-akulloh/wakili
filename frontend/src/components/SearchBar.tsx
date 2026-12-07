import { useState, type FormEvent } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useCounties, useLegalFields } from '../lib/hooks'
import Icon from './Icon'

export default function SearchBar({ compact = false }: { compact?: boolean }) {
  const [params] = useSearchParams()
  const fields = useLegalFields()
  const counties = useCounties()
  const navigate = useNavigate()
  const [speciality, setSpeciality] = useState(compact ? params.get('speciality') ?? '' : '')
  const [location, setLocation] = useState(compact ? params.get('location') ?? '' : '')

  function submit(e: FormEvent) {
    e.preventDefault()
    const next = compact ? new URLSearchParams(params) : new URLSearchParams()
    next.delete('page')
    for (const [k, v] of [['speciality', speciality], ['location', location]]) {
      if (v) next.set(k, v)
      else next.delete(k)
    }
    navigate(`/lawyers?${next}`)
  }

  return (
    <form className={`search-bar ${compact ? 'search-compact' : ''}`} onSubmit={submit}>
      <label>
        <span>Area of practice</span>
        <select value={speciality} onChange={(e) => setSpeciality(e.target.value)}>
          <option value="">All specialities</option>
          {fields.map((f) => <option key={f.id} value={f.slug}>{f.name}</option>)}
        </select>
      </label>
      <label>
        <span>Location</span>
        <select value={location} onChange={(e) => setLocation(e.target.value)}>
          <option value="">Anywhere in Kenya</option>
          {counties.map((c) => <option key={c}>{c}</option>)}
        </select>
      </label>
      <button className="button button-navy" type="submit">
        <Icon name="search" size={16} /> Search
      </button>
    </form>
  )
}
