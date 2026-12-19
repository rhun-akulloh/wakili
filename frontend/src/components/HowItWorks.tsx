const STEPS = [
  ['01', 'Find the right advocate', 'Search by expertise and location, then compare verified profiles and client reviews.'],
  ['02', 'Send a private request', 'Describe your matter in your own words. Only the advocate you select can see it.'],
  ['03', 'Connect securely', 'Once accepted, a private channel opens for messages and case updates.'],
]

export default function HowItWorks() {
  return (
    <section className="section how-section" id="how">
      <div className="section-heading split-heading">
        <div>
          <span className="eyebrow gold">How it works</span>
          <h2>From search to sound counsel</h2>
        </div>
        <p>No cold calls, no middlemen. You choose the advocate, then communicate securely once your request is accepted.</p>
      </div>
      <div className="steps">
        {STEPS.map(([n, title, copy]) => (
          <article className="step" key={n}>
            <span>{n}</span>
            <h3>{title}</h3>
            <p>{copy}</p>
          </article>
        ))}
      </div>
    </section>
  )
}
