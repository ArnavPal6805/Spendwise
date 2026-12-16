import { useState } from 'react'
import { CircleAlert, FileUp, LoaderCircle } from 'lucide-react'
import { api } from '../lib/api'
import { useFinanceMutation } from '../lib/queries'
import type { ColumnMapping, ImportPreview, ImportResult } from '../lib/types'
import { Modal } from './ui'
import { errorText, useToast } from './Toast'

const ROLES: { key: keyof ColumnMapping; label: string; hint: string }[] = [
  { key: 'date', label: 'Date', hint: 'Required' },
  { key: 'description', label: 'Description', hint: 'Required' },
  { key: 'amount', label: 'Amount', hint: 'Signed amount, or leave empty and use debit + credit' },
  { key: 'debit', label: 'Debit / money out', hint: 'Optional' },
  { key: 'credit', label: 'Credit / money in', hint: 'Optional' },
  { key: 'account', label: 'Account', hint: 'Optional, per-row account name' },
]

export function ImportDialog({ onClose }: { onClose: () => void }) {
  const toast = useToast()
  const [file, setFile] = useState<File | null>(null)
  const [password, setPassword] = useState('')
  const [needsPassword, setNeedsPassword] = useState(false)
  const [account, setAccount] = useState('')
  const [preview, setPreview] = useState<ImportPreview | null>(null)
  const [mapping, setMapping] = useState<ColumnMapping | null>(null)
  const [result, setResult] = useState<ImportResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const doImport = useFinanceMutation(async () => {
    const form = new FormData()
    form.append('file', file!)
    form.append('account', account.trim() || file!.name.replace(/\.[^.]+$/, ''))
    if (password) form.append('pdf_password', password)
    for (const role of ROLES) {
      const column = mapping?.[role.key]
      if (column) form.append(`${role.key}_column`, column)
    }
    return api.upload<ImportResult>('/imports', form)
  })

  async function choose(selected: File | undefined, pdfPassword = password) {
    if (!selected) return
    if (selected !== file) { setPassword(''); setNeedsPassword(false); pdfPassword = '' }
    setFile(selected); setError(''); setBusy(true); setPreview(null)
    try {
      const form = new FormData()
      form.append('file', selected)
      if (pdfPassword) form.append('pdf_password', pdfPassword)
      const p = await api.upload<ImportPreview>('/imports/preview', form)
      setPreview(p); setMapping(p.detected)
      if (!account) setAccount(p.detected.account ? '' : selected.name.replace(/\.[^.]+$/, ''))
    } catch (err) {
      const message = errorText(err)
      if (/password/i.test(message)) setNeedsPassword(true)
      setError(message)
    } finally { setBusy(false) }
  }

  const ready = mapping?.date && mapping.description && (mapping.amount || (mapping.debit && mapping.credit))

  return (
    <Modal title="Import a bank statement" subtitle="CSV or PDF statements from any bank or card. Nothing leaves your SpendWise server." onClose={onClose} wide>
      {result ? (
        <div className="import-result">
          <div className="stat-row">
            <div><strong>{result.imported}</strong><span>imported</span></div>
            <div><strong>{result.duplicates}</strong><span>already imported</span></div>
            <div><strong>{result.invalid_rows}</strong><span>invalid</span></div>
            <div><strong>{result.zero_amount}</strong><span>zero amount</span></div>
          </div>
          {result.errors.length > 0 && (
            <div className="hint warn"><CircleAlert size={14} /> Some rows were skipped:
              <ul>{result.errors.slice(0, 5).map(e => <li key={e.row}>Row {e.row}: {e.error}</li>)}</ul>
            </div>
          )}
          <div className="modal-actions"><button className="button primary" onClick={onClose}>Done</button></div>
        </div>
      ) : (
        <div className="form">
          <label className="dropzone">
            {busy ? <LoaderCircle className="spin" /> : <FileUp />}
            <strong>{file ? file.name : 'Choose a CSV or PDF statement'}</strong>
            <span>{preview ? `${preview.row_count} rows detected · choose another file` : 'Date, description and amount (or debit/credit) columns'}</span>
            <input type="file" accept=".csv,.txt,.pdf" hidden onChange={e => { void choose(e.target.files?.[0]); e.currentTarget.value = '' }} />
          </label>
          {error && <div className="hint danger"><CircleAlert size={14} /> {error}</div>}
          {needsPassword && file && (
            <form className="row" onSubmit={e => { e.preventDefault(); void choose(file, password) }}>
              <input type="password" aria-label="PDF password" placeholder="PDF password" value={password} onChange={e => setPassword(e.target.value)} autoFocus style={{ flex: 1 }} />
              <button className="button secondary" disabled={!password || busy}>Unlock</button>
            </form>
          )}
          {preview && mapping && (
            <>
              <label>Account name<input value={account} onChange={e => setAccount(e.target.value)} placeholder="e.g. HDFC Savings" maxLength={120} /></label>
              <h3 className="form-section">Column mapping <span>Detected automatically; adjust if needed</span></h3>
              <div className="mapping-grid">
                {ROLES.map(role => (
                  <label key={role.key}>{role.label}<small>{role.hint}</small>
                    <select value={mapping[role.key] ?? ''} onChange={e => setMapping({ ...mapping, [role.key]: e.target.value || null })}>
                      <option value="">— none —</option>
                      {preview.columns.map(c => <option key={c} value={c}>{c}</option>)}
                    </select>
                  </label>
                ))}
              </div>
              <h3 className="form-section">Preview <span>First {preview.sample_rows.length} rows</span></h3>
              <div className="table-wrap preview-table">
                <table>
                  <thead><tr>{preview.columns.map(c => <th key={c}>{c}</th>)}</tr></thead>
                  <tbody>{preview.sample_rows.map((row, i) => <tr key={i}>{preview.columns.map(c => <td key={c}>{row[c]}</td>)}</tr>)}</tbody>
                </table>
              </div>
              <p className="hint">Positive amounts are treated as money out and negative as money in, unless you map debit and credit columns.</p>
            </>
          )}
          <div className="modal-actions">
            <button className="button secondary" onClick={onClose}>Cancel</button>
            <button className="button primary" disabled={!ready || doImport.isPending} onClick={async () => {
              try {
                const r = await doImport.mutateAsync(undefined)
                setResult(r)
                toast(`Imported ${r.imported} transaction${r.imported === 1 ? '' : 's'}.`)
              } catch (err) { setError(errorText(err)) }
            }}>{doImport.isPending ? 'Importing…' : 'Import transactions'}</button>
          </div>
        </div>
      )}
    </Modal>
  )
}
