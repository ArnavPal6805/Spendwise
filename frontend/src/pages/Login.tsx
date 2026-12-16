import { useState } from 'react'
import { Wallet } from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import { errorText } from '../components/Toast'

const DEMO = { email: import.meta.env.VITE_DEMO_EMAIL as string | undefined, password: import.meta.env.VITE_DEMO_PASSWORD as string | undefined }

export default function Login() {
  const { login, register } = useAuth()
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [form, setForm] = useState({ name: '', email: '', password: '', currency: 'INR' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e: React.FormEvent, demo = false) {
    e.preventDefault()
    setBusy(true); setError('')
    try {
      if (demo && DEMO.email && DEMO.password) await login(DEMO.email, DEMO.password)
      else if (mode === 'login') await login(form.email, form.password)
      else await register(form)
    } catch (err) { setError(errorText(err)) } finally { setBusy(false) }
  }

  return (
    <div className="auth-page">
      <div className="auth-hero">
        <div className="brand"><div className="brand-icon"><Wallet size={19} /></div><span>spend<span className="brand-accent">wise</span></span></div>
        <h1>Every rupee, accounted for.</h1>
        <p>Import a bank statement, CSV or PDF. SpendWise files every line under a category, tracks budgets and subscriptions, and flags anything unusual.</p>
        <table className="ledger-sample" aria-label="Example of categorised statement lines">
          <caption>From statement to ledger</caption>
          <tbody>
            <tr><td>UPI/SWIGGY/881201</td><td>Dining</td><td>−450.00</td></tr>
            <tr><td>NETFLIX.COM SUBSCRIPTION</td><td>Entertainment</td><td>−649.00</td></tr>
            <tr><td>BESCOM ELECTRICITY</td><td>Bills &amp; Utilities</td><td>−1,462.00</td></tr>
            <tr><td>SALARY ACME CORP</td><td>Income</td><td>+85,000.00</td></tr>
          </tbody>
        </table>
      </div>
      <div className="auth-card">
        <div className="segmented full">
          <button className={mode === 'login' ? 'active' : ''} onClick={() => { setMode('login'); setError('') }}>Sign in</button>
          <button className={mode === 'register' ? 'active' : ''} onClick={() => { setMode('register'); setError('') }}>Create account</button>
        </div>
        <form className="form" onSubmit={submit}>
          {mode === 'register' && <label>Name<input required autoComplete="name" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} /></label>}
          <label>Email<input required type="email" autoComplete="email" value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} /></label>
          <label>Password<input required type="password" minLength={mode === 'register' ? 8 : undefined} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} value={form.password} onChange={e => setForm({ ...form, password: e.target.value })} />
            {mode === 'register' && <small>At least 8 characters.</small>}</label>
          {mode === 'register' && (
            <label>Currency<select value={form.currency} onChange={e => setForm({ ...form, currency: e.target.value })}>{['INR', 'USD', 'EUR', 'GBP', 'AED', 'SGD', 'AUD', 'CAD', 'JPY'].map(c => <option key={c}>{c}</option>)}</select></label>
          )}
          {error && <div className="hint danger" role="alert">{error}</div>}
          <button className="button primary full" disabled={busy}>{busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}</button>
          {DEMO.email && mode === 'login' && <button type="button" className="button secondary full" disabled={busy} onClick={e => submit(e, true)}>Explore the demo account</button>}
        </form>
      </div>
    </div>
  )
}
