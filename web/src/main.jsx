import { StrictMode, Suspense, lazy } from 'react'
import { createRoot } from 'react-dom/client'
import { MotionConfig } from 'motion/react'
import '@fontsource-variable/geist'
import '@fontsource-variable/geist-mono'
import { applyTokens } from './design/tokens.js'
import { parseReport } from './lib/link.js'
import './styles/app.css'
const App = lazy(() => import('./App.jsx'))
const Landing = lazy(() => import('./landing/Landing.jsx'))
const shared = new URLSearchParams(window.location.search)
const landing = window.location.pathname === '/' && !['bbox', 'job', 'tab', 'report'].some(key => shared.has(key))

applyTokens()

// ?report=<result id> is the printable area report; anything else is the map.
const report = parseReport(window.location.search)
const ReportPage = lazy(() => import('./report/ReportPage.jsx'))

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      <Suspense fallback={null}>
      {report
        ? <ReportPage resultId={report.resultId} name={report.name} />
         : landing ? <Landing /> : <App />}
      </Suspense>
    </MotionConfig>
  </StrictMode>,
)
