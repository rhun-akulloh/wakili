import { useSearchParams } from 'react-router-dom'
import { useApi, useCounties, useLegalFields } from '../lib/hooks'
import type { Lawyer, Page } from '../lib/types'
import Header from '../components/Header'
import SearchBar from '../components/SearchBar'
import { ResultCard } from '../components/LawyerCards'

export default function Search() {
  const [params, setParams] = useSearchParams()
  const fields = useLegalFields()
  const counties = useCounties()
  const { data, loading, error } = useApi<Page<Lawyer>>(`lawyers/?${params}`)
  const page = Number(params.get('page') || 1)

  function update(key: string, value: string) {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    if (key !== 'page') next.delete('page')
    setParams(next)
  }

  const fieldName = fields.find((f) => f.slug === params.get('speciality'))?.name
  const location = params.get('location')
  const title = fieldName && location ? `${fieldName} in ${location}` : fieldName ?? (location ? `Advocates in ${location}` : 'All advocates')

  return (
    <div className="page-shell">
      <Header />
      <section className="search-head">
        <div className="inner">
          <span className="eyebrow gold">Find an advocate</span>
          <h1>Legal help, where you need it.</h1>
          <SearchBar key={params.toString()} compact />
        </div>
      </section>
      <main className="inner results-layout">
        <aside className="filters">
          <div className="filter-heading">
            <h3>Refine results</h3>
            <button onClick={() => setParams({})}>Clear all</button>
          </div>
          <label>
            Name
            <input
              placeholder="Search by name"
              defaultValue={params.get('q') ?? ''}
              onKeyDown={(e) => e.key === 'Enter' && update('q', e.currentTarget.value)}
              onBlur={(e) => e.target.value !== (params.get('q') ?? '') && update('q', e.target.value)}
            />
          </label>
          <label>
            Area of practice
            <select value={params.get('speciality') ?? ''} onChange={(e) => update('speciality', e.target.value)}>
              <option value="">All specialities</option>
              {fields.map((f) => <option key={f.id} value={f.slug}>{f.name}</option>)}
            </select>
          </label>
          <label>
            Location
            <select value={params.get('location') ?? ''} onChange={(e) => update('location', e.target.value)}>
              <option value="">All locations</option>
              {counties.map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
          <fieldset>
            <legend>Services</legend>
            <label className="check">
              <input type="checkbox" checked={params.get('pro_bono') === 'true'} onChange={(e) => update('pro_bono', e.target.checked ? 'true' : '')} /> Offers pro bono
            </label>
          </fieldset>
        </aside>
        <div className="results">
          <div className="results-top">
            <div>
              <span className="eyebrow gold">
                {loading ? 'Searching…' : `${data?.count ?? 0} verified advocate${data?.count === 1 ? '' : 's'}`}
              </span>
              <h2>{title}</h2>
            </div>
            <label>
              Sort by
              <select value={params.get('ordering') ?? ''} onChange={(e) => update('ordering', e.target.value)}>
                <option value="">Recommended</option>
                <option value="-average_rating">Highest rated</option>
                <option value="admission_year">Most experienced</option>
              </select>
            </label>
          </div>
          {error && <div className="alert alert-error">{error}</div>}
          <div className="result-list">
            {data?.results.map((l) => <ResultCard key={l.id} lawyer={l} />)}
            {data && data.count === 0 && <div className="empty">No verified advocates match these filters yet. Try another location or speciality.</div>}
          </div>
          {data && (data.next || data.previous) && (
            <div className="pager">
              <button className="button button-outline button-small" disabled={!data.previous} onClick={() => update('page', String(page - 1))}>Previous</button>
              <button className="button button-outline button-small" disabled={!data.next} onClick={() => update('page', String(page + 1))}>Next</button>
            </div>
          )}
        </div>
      </main>
    </div>
  )
}
