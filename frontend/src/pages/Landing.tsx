import { useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useApi } from '../lib/hooks'
import type { IconName } from '../components/Icon'
import type { LawyerListing, Page } from '../lib/types'
import Header from '../components/Header'
import Footer from '../components/Footer'
import SearchBar from '../components/SearchBar'
import Icon from '../components/Icon'
import { LawyerCard } from '../components/LawyerCards'
import HowItWorks from '../components/HowItWorks'

export default function Landing() {
  const { hash } = useLocation()
  const { data: featured } = useApi<Page<LawyerListing>>('lawyers/?ordering=-average_rating')

  useEffect(() => {
    if (hash === '#how') setTimeout(() => document.getElementById('how')?.scrollIntoView({ behavior: 'smooth' }), 20)
  }, [hash])

  return (
    <>
      <div className="hero-wrap">
        <Header />
        <main className="hero">
          <div className="eyebrow">Verified advocates across Kenya</div>
          <h1>
            Trusted counsel,
            <br />
            when it matters.
          </h1>
          <p>Find a verified advocate by expertise and location. Send a private request and take the next step with confidence.</p>
          <SearchBar />
          <div className="popular">
            Popular: <Link to="/lawyers?speciality=environmental-and-land-law">Land disputes</Link>
            <Link to="/lawyers?speciality=family-law">Divorce</Link>
            <Link to="/lawyers?speciality=corporate-law">Company registration</Link>
          </div>
        </main>
      </div>

      <HowItWorks />

      {!!featured?.results.length && (
        <section className="section featured-section">
          <div className="section-heading row-heading">
            <div>
              <span className="eyebrow gold">Featured advocates</span>
              <h2>Practising across Kenya</h2>
            </div>
            <Link className="link-button" to="/lawyers">
              Browse all advocates <Icon name="arrow" size={16} />
            </Link>
          </div>
          <div className="lawyer-grid">
            {featured.results.slice(0, 4).map((l) => <LawyerCard key={l.id} lawyer={l} />)}
          </div>
        </section>
      )}

      <section className="trust-section">
        <div className="section trust-inner">
          <div className="trust-intro">
            <span className="eyebrow">Why Wakili</span>
            <h2>
              Every advocate checked.
              <br />
              Every review earned.
            </h2>
            <p>Trust is the whole point of a lawyer. We verify credentials before anyone appears here and only invite reviews after a matter closes.</p>
          </div>
          <div className="trust-list">
            <TrustItem icon="shield" title="Verified advocates" copy="Each advocate is checked against the Law Society of Kenya register." />
            <TrustItem icon="message" title="Reviews from real clients" copy="A review can only be left once an advocate accepts and completes a matter." />
            <TrustItem icon="lock" title="Private by design" copy="Case details and messages are visible only to you and your advocate." />
          </div>
        </div>
      </section>
      <Footer />
    </>
  )
}

function TrustItem({ icon, title, copy }: { icon: IconName; title: string; copy: string }) {
  return (
    <div className="trust-item">
      <div className="trust-icon"><Icon name={icon} /></div>
      <div>
        <h3>{title}</h3>
        <p>{copy}</p>
      </div>
    </div>
  )
}
