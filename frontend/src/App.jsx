import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useAuth } from './lib/auth'
import Layout from './components/Layout'
import ErrorBoundary from './components/ErrorBoundary'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Hierarchy from './pages/Hierarchy'
import PmoPage from './pages/PmoPage'
import Projects from './pages/Projects'
import ProjectPage from './pages/ProjectPage'
import NewProject from './pages/NewProject'
import Accounts from './pages/Accounts'
import Resources from './pages/Resources'
import Templates from './pages/Templates'
import Knowledge from './pages/Knowledge'
import Compliance from './pages/Compliance'
import Meetings from './pages/Meetings'
import Admin from './pages/Admin'

function Protected({ children }) {
  const { me, loading } = useAuth()
  if (loading) return <div className="boot"><div className="logo-mark">P</div></div>
  if (!me) return <Navigate to="/login" replace />
  return children
}

export default function App() {
  const location = useLocation()
  const { me } = useAuth()
  return (
    <Routes>
      <Route path="/login" element={me ? <Navigate to="/" replace /> : <Login />} />
      <Route path="*" element={
        <Protected>
          <Layout>
            {/* Keyed by path: each page plays its enter animation. No exit-wait, which could leave a blank screen
                when navigating quickly; an error boundary keeps a failed page from blanking the app. */}
            <ErrorBoundary resetKey={location.pathname}>
              <Routes location={location} key={location.pathname}>
                <Route path="/" element={<Dashboard />} />
                <Route path="/hierarchy" element={<Hierarchy />} />
                <Route path="/pmos/:id" element={<PmoPage />} />
                <Route path="/projects" element={<Projects />} />
                <Route path="/projects/new" element={<NewProject />} />
                <Route path="/projects/:id" element={<ProjectPage />} />
                <Route path="/accounts" element={<Accounts />} />
                <Route path="/resources" element={<Resources />} />
                <Route path="/templates" element={<Templates />} />
                <Route path="/knowledge" element={<Knowledge />} />
                <Route path="/compliance" element={<Compliance />} />
                <Route path="/meetings" element={<Meetings />} />
                <Route path="/admin" element={<Admin />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </ErrorBoundary>
          </Layout>
        </Protected>
      } />
    </Routes>
  )
}
