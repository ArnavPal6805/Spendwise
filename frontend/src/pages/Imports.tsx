import { useOutletContext } from 'react-router-dom'
import { FileUp, Undo2 } from 'lucide-react'
import { useMoney } from '../auth/AuthContext'
import { errorText, useToast } from '../components/Toast'
import { Empty, ErrorState, Panel, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { useFinanceMutation, useImports } from '../lib/queries'

export default function Imports() {
  const toast = useToast()
  const money = useMoney()
  const { openImport } = useOutletContext<{ openImport: () => void }>()
  const { data = [], isLoading, error, refetch } = useImports()
  const undo = useFinanceMutation((id: number) => api.del<{ deleted_transactions: number }>(`/imports/${id}`))
  return (
    <>
      <div className="page-heading">
        <div><div className="eyebrow">Your data trail</div><h1>Import history</h1><p className="subtitle">Every statement you've imported. Undo an import to remove exactly the transactions it added.</p></div>
        <div className="heading-actions"><button className="button primary" onClick={openImport}><FileUp size={15} /> Import statement</button></div>
      </div>
      <Panel>
        {isLoading ? <Spinner /> : error ? <ErrorState error={error} onRetry={() => refetch()} /> : data.length === 0 ? <Empty title="No imports yet" action={<button className="button primary" onClick={openImport}><FileUp size={15} /> Import a CSV</button>} /> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>File</th><th>Imported on</th><th className="amount-col">Rows</th><th className="amount-col">Added</th><th className="amount-col">Duplicates</th><th className="amount-col">Invalid</th><th /></tr></thead>
              <tbody>{data.map(b => (
                <tr key={b.id}>
                  <td><strong>{b.filename}</strong></td>
                  <td className="muted-cell">{new Date(b.created_at).toLocaleString(money.locale, { dateStyle: 'medium', timeStyle: 'short' })}</td>
                  <td className="amount-col">{b.rows_seen}</td>
                  <td className="amount-col pos">{b.imported}</td>
                  <td className="amount-col muted">{b.duplicates}</td>
                  <td className={`amount-col ${b.invalid ? 'neg' : 'muted'}`}>{b.invalid}</td>
                  <td className="amount-col"><button className="button ghost small" onClick={async () => {
                    if (!confirm(`Remove the ${b.imported} transactions added by ${b.filename}?`)) return
                    try { const r = await undo.mutateAsync(b.id); toast(`Removed ${r.deleted_transactions} transactions.`) } catch (err) { toast(errorText(err), 'error') }
                  }}><Undo2 size={13} /> Undo</button></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Panel>
    </>
  )
}
