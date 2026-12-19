import { Link } from 'react-router-dom'
import { PageLayout } from '../components/AppShell'
import { useAuth } from '../lib/auth'

export default function NotFound() {
  const { user } = useAuth()
  return (
    <PageLayout>
      <div className="inner loading">
        <h1>Page not found</h1>
        {user ? (
          <Link className="button button-navy" to="/dashboard">Go to my dashboard</Link>
        ) : (
          <Link className="button button-navy" to="/">Go home</Link>
        )}
      </div>
    </PageLayout>
  )
}
