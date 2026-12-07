import { Link } from 'react-router-dom'
import Header from '../components/Header'

export default function NotFound() {
  return (
    <div className="page-shell">
      <Header />
      <main className="inner loading">
        <h1>Page not found</h1>
        <Link className="button button-navy" to="/">Go home</Link>
      </main>
    </div>
  )
}
