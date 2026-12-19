import { useEffect } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import RequireAuth from './components/RequireAuth'
import GuestOnly from './components/GuestOnly'
import Landing from './pages/Landing'
import Auth from './pages/Auth'
import Search from './pages/Search'
import LawyerProfile from './pages/LawyerProfile'
import Dashboard from './pages/Dashboard'
import Messages from './pages/Messages'
import ReviewForm from './pages/ReviewForm'
import NotFound from './pages/NotFound'
import HowItWorksPage from './pages/HowItWorksPage'

export default function App() {
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])

  return (
    <Routes>
      <Route index element={<GuestOnly><Landing /></GuestOnly>} />
      <Route path="how-it-works" element={<HowItWorksPage />} />
      <Route path="signin" element={<Auth key="signin" />} />
      <Route path="register" element={<Auth key="register" register />} />
      <Route path="lawyers" element={<Search />} />
      <Route path="lawyers/:id" element={<LawyerProfile />} />
      <Route path="dashboard" element={<RequireAuth><Dashboard /></RequireAuth>} />
      <Route path="messages" element={<Navigate to="/dashboard?tab=messages" replace />} />
      <Route path="messages/:id" element={<RequireAuth><Messages /></RequireAuth>} />
      <Route path="cases/:id/review" element={<RequireAuth><ReviewForm /></RequireAuth>} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  )
}
