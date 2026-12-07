import { Link } from 'react-router-dom'
import { Logo } from './ui'

export default function Footer() {
  return (
    <footer>
      <div className="footer-main">
        <div>
          <Logo />
          <p>Connecting people in Kenya with verified advocates.</p>
        </div>
        <div>
          <h4>Clients</h4>
          <Link to="/lawyers">Find a lawyer</Link>
          <Link to="/dashboard">My requests</Link>
          <Link to="/signin">Sign in</Link>
        </div>
        <div>
          <h4>Advocates</h4>
          <Link to="/register?role=lawyer">Join as an advocate</Link>
          <Link to="/dashboard">Advocate portal</Link>
          <Link to="/lawyers?pro_bono=true">Pro bono</Link>
        </div>
        <div>
          <h4>Company</h4>
          <span>About</span>
          <span>Privacy</span>
          <span>Terms</span>
        </div>
      </div>
      <div className="footer-bottom">
        <span>© {new Date().getFullYear()} Wakili. Nairobi, Kenya.</span>
        <span>Built for access to justice.</span>
      </div>
    </footer>
  )
}
