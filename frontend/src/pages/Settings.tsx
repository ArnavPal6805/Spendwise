import { useState } from 'react'
import { useAuth } from '../auth/AuthContext'
import { errorText, useToast } from '../components/Toast'
import { Panel } from '../components/ui'
import { api } from '../lib/api'
import { useAIStatus, useInvalidateFinance } from '../lib/queries'
import type { User } from '../lib/types'

const CURRENCIES = ['INR', 'USD', 'EUR', 'GBP', 'AED', 'SGD', 'AUD', 'CAD', 'JPY']
const LOCALES = [
  { value: 'en-IN', label: 'English (India) · 1,00,000.00' },
  { value: 'en-US', label: 'English (US) · 100,000.00' },
  { value: 'en-GB', label: 'English (UK) · 100,000.00' },
  { value: 'de-DE', label: 'Deutsch · 100.000,00' },
  { value: 'fr-FR', label: 'Français · 100 000,00' },
]

export default function Settings() {
  const { user, setUser, logout } = useAuth()
  const toast = useToast()
  const invalidate = useInvalidateFinance()
  const { data: ai } = useAIStatus()
  const [profile, setProfile] = useState({ name: user?.name ?? '', currency: user?.currency ?? 'INR', locale: user?.locale ?? 'en-IN' })
  const [passwords, setPasswords] = useState({ current_password: '', new_password: '' })

  return (
    <>
      <div className="page-heading"><div><div className="eyebrow">Your account</div><h1>Settings</h1><p className="subtitle">Profile, display preferences and your data.</p></div></div>
      <div className="settings-grid">
        <Panel title="Profile & display" subtitle="Currency and number format apply everywhere in the app.">
          <form className="form" onSubmit={async e => {
            e.preventDefault()
            try { setUser(await api.patch<User>('/me', profile)); await invalidate(); toast('Settings saved.') } catch (err) { toast(errorText(err), 'error') }
          }}>
            <label>Name<input required maxLength={120} value={profile.name} onChange={e => setProfile({ ...profile, name: e.target.value })} /></label>
            <label>Email<input value={user?.email ?? ''} disabled /></label>
            <div className="form-row">
              <label>Currency<select value={profile.currency} onChange={e => setProfile({ ...profile, currency: e.target.value })}>{CURRENCIES.map(c => <option key={c}>{c}</option>)}</select></label>
              <label>Number format<select value={profile.locale} onChange={e => setProfile({ ...profile, locale: e.target.value })}>{LOCALES.map(l => <option key={l.value} value={l.value}>{l.label}</option>)}</select></label>
            </div>
            <p className="hint">SpendWise doesn't convert currencies: import statements in the currency you choose here.</p>
            <div className="modal-actions"><button className="button primary">Save changes</button></div>
          </form>
        </Panel>
        <Panel title="Password">
          <form className="form" onSubmit={async e => {
            e.preventDefault()
            try { await api.post('/me/password', passwords); setPasswords({ current_password: '', new_password: '' }); toast('Password changed.') } catch (err) { toast(errorText(err), 'error') }
          }}>
            <label>Current password<input type="password" required autoComplete="current-password" value={passwords.current_password} onChange={e => setPasswords({ ...passwords, current_password: e.target.value })} /></label>
            <label>New password<input type="password" required minLength={8} autoComplete="new-password" value={passwords.new_password} onChange={e => setPasswords({ ...passwords, new_password: e.target.value })} /></label>
            <div className="modal-actions"><button className="button primary">Change password</button></div>
          </form>
        </Panel>
        <Panel title="AI features" subtitle={ai?.enabled ? `Enabled · ${ai.model}` : 'Disabled on this server'}>
          <p className="muted small">
            {ai?.enabled
              ? 'AI categorisation sends merchant names and descriptions of uncategorised transactions to Google’s Gemini API. “Ask SpendWise” sends only aggregated totals. Nothing is sent unless you use these features.'
              : 'An administrator can enable AI categorisation and “Ask SpendWise” by setting GEMINI_API_KEY for the backend.'}
          </p>
        </Panel>
        <Panel title="Danger zone" className="danger-zone">
          <div className="danger-row">
            <div><strong>Delete all transactions</strong><p>Keeps your account, categories, rules, budgets and goals.</p></div>
            <button className="button danger" onClick={async () => {
              if (!confirm('Delete every transaction? This cannot be undone.')) return
              try { const r = await api.del<{ deleted: number }>('/me/transactions'); await invalidate(); toast(`Deleted ${r.deleted} transactions.`) } catch (err) { toast(errorText(err), 'error') }
            }}>Delete transactions</button>
          </div>
          <div className="danger-row">
            <div><strong>Delete account</strong><p>Permanently removes your account and all of its data.</p></div>
            <button className="button danger" onClick={async () => {
              if (prompt('Type DELETE to permanently delete your account.') !== 'DELETE') return
              try { await api.del('/me'); logout() } catch (err) { toast(errorText(err), 'error') }
            }}>Delete account</button>
          </div>
        </Panel>
      </div>
    </>
  )
}
