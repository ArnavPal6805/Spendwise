import { useState } from 'react'
import { Copy, Pencil, Plus, Trash2 } from 'lucide-react'
import { useMoney } from '../auth/AuthContext'
import { MonthPicker } from '../components/MonthPicker'
import { errorText, useToast } from '../components/Toast'
import { CategoryIcon, Empty, ErrorState, Modal, Panel, ProgressBar, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { currentMonth, daysUntil, monthEnd, monthLabel, shiftMonth } from '../lib/format'
import { useCategories, useFinanceMutation, useOverview } from '../lib/queries'
import type { BudgetStatus } from '../lib/types'

export default function Budgets() {
  const money = useMoney()
  const toast = useToast()
  const [month, setMonth] = useState(currentMonth())
  const [editing, setEditing] = useState<Partial<BudgetStatus> | null>(null)
  const { data: o, isLoading, error, refetch } = useOverview(month)
  const { data: categories = [] } = useCategories()
  const remove = useFinanceMutation((id: number) => api.del(`/budgets/${id}`))
  const copy = useFinanceMutation(() => api.post<{ created: number }>('/budgets/copy', { from_month: shiftMonth(month, -1), to_month: month }))

  const totalLimit = o?.budgets.reduce((s, b) => s + b.limit, 0) ?? 0
  const totalSpent = o?.budgets.reduce((s, b) => s + b.spent, 0) ?? 0
  const isCurrent = month === currentMonth()
  const daysLeft = isCurrent ? daysUntil(monthEnd(month)) + 1 : 0
  const unbudgeted = o?.category_spend.filter(c => c.id && !o.budgets.some(b => b.category_id === c.id)) ?? []

  return (
    <>
      <div className="page-heading">
        <div><div className="eyebrow">Spend with intent</div><h1>Budgets</h1><p className="subtitle">Monthly limits per category for {monthLabel(month, money.locale)}.</p></div>
        <div className="heading-actions">
          <MonthPicker month={month} onChange={setMonth} />
          <button className="button secondary" disabled={copy.isPending} onClick={async () => {
            try { const r = await copy.mutateAsync(undefined); toast(r.created ? `Copied ${r.created} budgets from last month.` : 'Nothing new to copy from last month.') } catch (err) { toast(errorText(err), 'error') }
          }}><Copy size={15} /> Copy last month</button>
          <button className="button primary" onClick={() => setEditing({})}><Plus size={15} /> Add budget</button>
        </div>
      </div>
      {isLoading ? <Spinner /> : error || !o ? <ErrorState error={error} onRetry={() => refetch()} /> : (
        <>
          {o.budgets.length > 0 && (
            <Panel className="budget-summary">
              <div className="row spread">
                <div><span className="muted small">Total budgeted spending</span><h3>{money(totalSpent)} <span className="muted">of {money(totalLimit)}</span></h3></div>
                {isCurrent && totalLimit > totalSpent && <div className="right"><span className="muted small">Safe to spend per day</span><h3>{money((totalLimit - totalSpent) / Math.max(1, daysLeft))}</h3></div>}
              </div>
              <ProgressBar percent={totalLimit ? (totalSpent / totalLimit) * 100 : 0} danger={totalSpent > totalLimit} />
            </Panel>
          )}
          <Panel>
            {o.budgets.length ? (
              <div className="budget-list">
                {o.budgets.map(b => {
                  const cat = categories.find(c => c.id === b.category_id)
                  return (
                    <div className="budget-row" key={b.id}>
                      <div className="budget-title">
                        <span className="category-name"><span className="merchant-icon small" style={{ color: b.color, background: `${b.color}1f` }}><CategoryIcon icon={cat?.icon} size={13} /></span><strong>{b.category}</strong></span>
                        <div className="row">
                          <span className="muted small">{money(b.spent)} of {money(b.limit)}</span>
                          <button className="icon-button ghost" aria-label={`Edit ${b.category} budget`} onClick={() => setEditing(b)}><Pencil size={14} /></button>
                          <button className="icon-button ghost" aria-label={`Delete ${b.category} budget`} onClick={async () => { try { await remove.mutateAsync(b.id); toast('Budget removed.') } catch (err) { toast(errorText(err), 'error') } }}><Trash2 size={14} /></button>
                        </div>
                      </div>
                      <ProgressBar percent={b.percent} color={b.color} danger={b.percent > 100} />
                      <div className={`budget-remaining ${b.remaining < 0 ? 'neg' : b.percent >= 80 ? 'warn' : ''}`}>
                        {b.remaining >= 0 ? `${money(b.remaining)} left · ${b.percent}% used` : `${money(Math.abs(b.remaining))} over budget`}
                      </div>
                    </div>
                  )
                })}
              </div>
            ) : <Empty title="No budgets for this month" action={<button className="button primary" onClick={() => setEditing({})}><Plus size={15} /> Add your first budget</button>}>Set a limit for any expense category, or copy last month's budgets.</Empty>}
          </Panel>
          {unbudgeted.length > 0 && (
            <Panel title="Spending without a budget" subtitle="Categories you spent in this month that have no limit">
              <div className="chips">{unbudgeted.map(c => <button key={c.name} className="chip" onClick={() => setEditing({ category_id: c.id!, limit: Math.ceil(c.amount / 500) * 500 })}><CategoryIcon icon={c.icon} size={12} /> {c.name} · {money(c.amount)} <Plus size={12} /></button>)}</div>
            </Panel>
          )}
        </>
      )}
      {editing && <BudgetForm month={month} initial={editing} onClose={() => setEditing(null)} />}
    </>
  )
}

function BudgetForm({ month, initial, onClose }: { month: string; initial: Partial<BudgetStatus>; onClose: () => void }) {
  const toast = useToast()
  const money = useMoney()
  const { data: categories = [] } = useCategories()
  const expense = categories.filter(c => c.kind === 'expense')
  const [categoryId, setCategoryId] = useState(String(initial.category_id ?? expense[0]?.id ?? ''))
  const [limit, setLimit] = useState(initial.limit ? String(initial.limit) : '')
  const save = useFinanceMutation(() => api.put('/budgets', { month, category_id: Number(categoryId), limit_amount: Number(limit) }))
  return (
    <Modal title={initial.id ? 'Edit budget' : 'Create a budget'} subtitle={`Monthly limit for ${monthLabel(month, money.locale)}`} onClose={onClose}>
      <form className="form" onSubmit={async e => { e.preventDefault(); try { await save.mutateAsync(undefined); toast('Budget saved.'); onClose() } catch (err) { toast(errorText(err), 'error') } }}>
        <label>Category<select value={categoryId} disabled={Boolean(initial.id)} onChange={e => setCategoryId(e.target.value)}>{expense.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        <label>Limit ({money.currency})<input type="number" min="1" step="0.01" required value={limit} onChange={e => setLimit(e.target.value)} /></label>
        <div className="modal-actions"><button type="button" className="button secondary" onClick={onClose}>Cancel</button><button className="button primary" disabled={save.isPending || !categoryId}>Save budget</button></div>
      </form>
    </Modal>
  )
}
