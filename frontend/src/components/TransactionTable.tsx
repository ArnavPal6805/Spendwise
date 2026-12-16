import { useState } from 'react'
import { Copy, EyeOff, Sparkles, Trash2 } from 'lucide-react'
import { api } from '../lib/api'
import { formatDate } from '../lib/format'
import { useCategories, useFinanceMutation } from '../lib/queries'
import type { Transaction } from '../lib/types'
import { useMoney } from '../auth/AuthContext'
import { CategoryBadge, CategoryIcon, Modal } from './ui'
import { errorText, useToast } from './Toast'

type Props = {
  txs: Transaction[]
  selectable?: boolean
  selected?: Set<number>
  onToggle?: (id: number) => void
  onToggleAll?: () => void
  compact?: boolean
}

export function TransactionTable({ txs, selectable, selected, onToggle, onToggleAll, compact }: Props) {
  const money = useMoney()
  const [editing, setEditing] = useState<Transaction | null>(null)
  const allSelected = selectable && txs.length > 0 && txs.every(t => selected?.has(t.id))
  return (
    <div className="table-wrap">
      <table className={compact ? 'compact-table' : undefined}>
        <thead>
          <tr>
            {selectable && <th className="check-col"><input type="checkbox" aria-label="Select all" checked={Boolean(allSelected)} onChange={onToggleAll} /></th>}
            <th>Transaction</th>
            <th className="category-col">Category</th>
            {!compact && <th>Account</th>}
            <th className="date-cell">Date</th>
            <th className="amount-col">Amount</th>
          </tr>
        </thead>
        <tbody>
          {txs.map(t => (
            <tr key={t.id} className={`clickable ${t.excluded ? 'excluded' : ''}`} onClick={() => setEditing(t)}>
              {selectable && (
                <td className="check-col" onClick={e => e.stopPropagation()}>
                  <input type="checkbox" aria-label={`Select ${t.merchant}`} checked={selected?.has(t.id) ?? false} onChange={() => onToggle?.(t.id)} />
                </td>
              )}
              <td>
                <div className="transaction-cell">
                  <div className="merchant-icon" style={t.category ? { color: t.category.color, background: `${t.category.color}1f` } : undefined}>
                    {t.category ? <CategoryIcon icon={t.category.icon} /> : t.merchant.slice(0, 1).toUpperCase()}
                  </div>
                  <div className="merchant-copy">
                    <strong>{t.merchant}</strong>
                    <span>
                      {t.description}
                      {t.is_duplicate_candidate && <em className="flag warn"><Copy size={10} /> possible duplicate</em>}
                      {t.excluded && <em className="flag"><EyeOff size={10} /> excluded</em>}
                      {t.categorized_by === 'ai' && <em className="flag ai"><Sparkles size={10} /> AI</em>}
                    </span>
                  </div>
                </div>
              </td>
              <td className="category-col"><CategoryBadge category={t.category} /></td>
              {!compact && <td className="muted-cell">{t.account?.name ?? '—'}</td>}
              <td className="date-cell">{formatDate(t.transaction_date, money.locale)}</td>
              <td className={`amount-col amount ${t.amount < 0 ? 'positive' : ''}`}>
                {t.amount < 0 ? '+' : '−'}{money(Math.abs(t.amount), { decimals: true })}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {editing && <TransactionEditor tx={editing} onClose={() => setEditing(null)} />}
    </div>
  )
}

function TransactionEditor({ tx, onClose }: { tx: Transaction; onClose: () => void }) {
  const money = useMoney()
  const toast = useToast()
  const { data: categories = [] } = useCategories()
  const [categoryId, setCategoryId] = useState<string>(tx.category ? String(tx.category.id) : '')
  const [notes, setNotes] = useState(tx.notes ?? '')
  const [merchant, setMerchant] = useState(tx.merchant)
  const [excluded, setExcluded] = useState(tx.excluded)
  const [makeRule, setMakeRule] = useState(false)

  const save = useFinanceMutation(async () => {
    await api.patch(`/transactions/${tx.id}`, {
      category_id: categoryId ? Number(categoryId) : null,
      clear_category: !categoryId && Boolean(tx.category),
      notes, merchant, excluded,
      is_duplicate_candidate: tx.is_duplicate_candidate ? false : undefined,
    })
    if (makeRule && categoryId) {
      const r = await api.post<{ applied: number }>('/rules', { pattern: merchant.toLowerCase(), category_id: Number(categoryId) })
      return r.applied
    }
    return null
  })
  const remove = useFinanceMutation(() => api.del(`/transactions/${tx.id}`))

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      const applied = await save.mutateAsync(undefined)
      toast(applied !== null ? `Saved, and a rule now covers ${applied} other transaction${applied === 1 ? '' : 's'}.` : 'Transaction updated.')
      onClose()
    } catch (err) { toast(errorText(err), 'error') }
  }

  return (
    <Modal title={tx.merchant} subtitle={`${formatDate(tx.transaction_date, money.locale)} · ${tx.amount < 0 ? 'Money in' : 'Money out'} ${money(Math.abs(tx.amount), { decimals: true })}`} onClose={onClose}>
      <form className="form" onSubmit={submit}>
        <p className="raw-description">{tx.description}</p>
        <label>Category
          <select value={categoryId} onChange={e => setCategoryId(e.target.value)}>
            <option value="">Uncategorized</option>
            {(['expense', 'income', 'transfer'] as const).map(kind => (
              <optgroup key={kind} label={kind[0].toUpperCase() + kind.slice(1)}>
                {categories.filter(c => c.kind === kind).map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
              </optgroup>
            ))}
          </select>
        </label>
        {categoryId && (
          <label className="checkbox">
            <input type="checkbox" checked={makeRule} onChange={e => setMakeRule(e.target.checked)} />
            Always categorise “{merchant}” like this (creates a rule)
          </label>
        )}
        <label>Merchant name<input value={merchant} maxLength={200} onChange={e => setMerchant(e.target.value)} /></label>
        <label>Notes<textarea value={notes} rows={2} maxLength={2000} onChange={e => setNotes(e.target.value)} placeholder="Add a note…" /></label>
        <label className="checkbox">
          <input type="checkbox" checked={excluded} onChange={e => setExcluded(e.target.checked)} />
          Exclude from totals and charts (e.g. a transfer or reimbursed expense)
        </label>
        {tx.is_duplicate_candidate && <p className="hint">Flagged as a possible duplicate. Saving marks it as reviewed; delete it if it really is a duplicate.</p>}
        <div className="modal-actions spread">
          <button type="button" className="button danger" disabled={remove.isPending} onClick={async () => {
            if (!confirm('Delete this transaction?')) return
            try { await remove.mutateAsync(undefined); toast('Transaction deleted.'); onClose() } catch (err) { toast(errorText(err), 'error') }
          }}><Trash2 size={15} /> Delete</button>
          <div className="row">
            <button type="button" className="button secondary" onClick={onClose}>Cancel</button>
            <button type="submit" className="button primary" disabled={save.isPending}>{save.isPending ? 'Saving…' : 'Save'}</button>
          </div>
        </div>
      </form>
    </Modal>
  )
}
