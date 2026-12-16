import { useState } from 'react'
import { Minus, Pencil, Plus, Target, Trash2 } from 'lucide-react'
import { useMoney } from '../auth/AuthContext'
import { errorText, useToast } from '../components/Toast'
import { CATEGORY_COLORS, Empty, ErrorState, Modal, Panel, ProgressBar, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { daysUntil, formatDate } from '../lib/format'
import { useGoalMutation, useGoals } from '../lib/queries'
import type { Goal } from '../lib/types'

export default function Goals() {
  const money = useMoney()
  const toast = useToast()
  const { data: goals = [], isLoading, error, refetch } = useGoals()
  const [editing, setEditing] = useState<Partial<Goal> | null>(null)
  const [contributing, setContributing] = useState<{ goal: Goal; sign: 1 | -1 } | null>(null)
  const remove = useGoalMutation((id: number) => api.del(`/goals/${id}`))

  return (
    <>
      <div className="page-heading">
        <div><div className="eyebrow">Save on purpose</div><h1>Savings goals</h1><p className="subtitle">Track progress and see how much to set aside each month.</p></div>
        <div className="heading-actions"><button className="button primary" onClick={() => setEditing({})}><Plus size={15} /> New goal</button></div>
      </div>
      {isLoading ? <Spinner /> : error ? <ErrorState error={error} onRetry={() => refetch()} /> : goals.length === 0 ? (
        <Panel><Empty title="No goals yet" action={<button className="button primary" onClick={() => setEditing({})}><Target size={15} /> Create a goal</button>}>An emergency fund, a trip, a new laptop: give your savings a target and a date.</Empty></Panel>
      ) : (
        <div className="goal-grid">
          {goals.map(g => {
            const pct = (g.saved_amount / g.target_amount) * 100
            const remaining = Math.max(0, g.target_amount - g.saved_amount)
            const days = g.target_date ? daysUntil(g.target_date) : null
            const monthsLeft = days !== null ? Math.max(1, Math.ceil(days / 30.4)) : null
            return (
              <div className="panel goal-card" key={g.id}>
                <div className="row spread">
                  <div className="row"><span className="goal-dot" style={{ background: g.color }} /><h3>{g.name}</h3></div>
                  <div className="row">
                    <button className="icon-button ghost" aria-label="Edit goal" onClick={() => setEditing(g)}><Pencil size={14} /></button>
                    <button className="icon-button ghost" aria-label="Delete goal" onClick={async () => { if (confirm(`Delete “${g.name}”?`)) { try { await remove.mutateAsync(g.id) } catch (err) { toast(errorText(err), 'error') } } }}><Trash2 size={14} /></button>
                  </div>
                </div>
                <div className="goal-amounts"><strong>{money(g.saved_amount)}</strong><span>of {money(g.target_amount)}</span></div>
                <ProgressBar percent={pct} color={g.color} />
                <div className="goal-meta">
                  <span>{Math.min(100, Math.round(pct))}% saved</span>
                  {pct >= 100 ? <span className="pos">Goal reached 🎉</span>
                    : days === null ? <span className="muted">No target date</span>
                    : days < 0 ? <span className="neg">Target date passed</span>
                    : <span>{money(remaining / monthsLeft!)}/month · by {formatDate(g.target_date!, money.locale)}</span>}
                </div>
                <div className="row">
                  <button className="button secondary small" onClick={() => setContributing({ goal: g, sign: 1 })}><Plus size={14} /> Add money</button>
                  <button className="button ghost small" disabled={g.saved_amount <= 0} onClick={() => setContributing({ goal: g, sign: -1 })}><Minus size={14} /> Withdraw</button>
                </div>
              </div>
            )
          })}
        </div>
      )}
      {editing && <GoalForm initial={editing} onClose={() => setEditing(null)} />}
      {contributing && <ContributionForm {...contributing} onClose={() => setContributing(null)} />}
    </>
  )
}

function GoalForm({ initial, onClose }: { initial: Partial<Goal>; onClose: () => void }) {
  const toast = useToast()
  const money = useMoney()
  const [form, setForm] = useState({
    name: initial.name ?? '', target_amount: initial.target_amount ? String(initial.target_amount) : '',
    saved_amount: initial.saved_amount ? String(initial.saved_amount) : '', target_date: initial.target_date ?? '',
    color: initial.color ?? CATEGORY_COLORS[0],
  })
  const save = useGoalMutation(() => {
    const body = { name: form.name, target_amount: Number(form.target_amount), saved_amount: Number(form.saved_amount || 0), target_date: form.target_date || null, color: form.color }
    return initial.id ? api.patch(`/goals/${initial.id}`, body) : api.post('/goals', body)
  })
  return (
    <Modal title={initial.id ? 'Edit goal' : 'New savings goal'} onClose={onClose}>
      <form className="form" onSubmit={async e => { e.preventDefault(); try { await save.mutateAsync(undefined); toast('Goal saved.'); onClose() } catch (err) { toast(errorText(err), 'error') } }}>
        <label>Name<input required maxLength={120} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} placeholder="e.g. Emergency fund" /></label>
        <div className="form-row">
          <label>Target ({money.currency})<input required type="number" min="1" step="0.01" value={form.target_amount} onChange={e => setForm({ ...form, target_amount: e.target.value })} /></label>
          <label>Already saved<input type="number" min="0" step="0.01" value={form.saved_amount} onChange={e => setForm({ ...form, saved_amount: e.target.value })} /></label>
        </div>
        <label>Target date (optional)<input type="date" value={form.target_date} onChange={e => setForm({ ...form, target_date: e.target.value })} /></label>
        <div className="color-row" role="radiogroup" aria-label="Colour">{CATEGORY_COLORS.map(c => <button type="button" key={c} role="radio" aria-checked={form.color === c} aria-label={c} className={`swatch ${form.color === c ? 'active' : ''}`} style={{ background: c }} onClick={() => setForm({ ...form, color: c })} />)}</div>
        <div className="modal-actions"><button type="button" className="button secondary" onClick={onClose}>Cancel</button><button className="button primary" disabled={save.isPending}>Save goal</button></div>
      </form>
    </Modal>
  )
}

function ContributionForm({ goal, sign, onClose }: { goal: Goal; sign: 1 | -1; onClose: () => void }) {
  const toast = useToast()
  const money = useMoney()
  const [amount, setAmount] = useState('')
  const save = useGoalMutation(() => api.post(`/goals/${goal.id}/contributions`, { amount: sign * Number(amount) }))
  return (
    <Modal title={sign > 0 ? `Add to “${goal.name}”` : `Withdraw from “${goal.name}”`} subtitle={`Currently saved: ${money(goal.saved_amount)}`} onClose={onClose}>
      <form className="form" onSubmit={async e => { e.preventDefault(); try { await save.mutateAsync(undefined); toast('Goal updated.'); onClose() } catch (err) { toast(errorText(err), 'error') } }}>
        <label>Amount ({money.currency})<input required type="number" min="0.01" step="0.01" max={sign < 0 ? goal.saved_amount : undefined} value={amount} onChange={e => setAmount(e.target.value)} /></label>
        <div className="modal-actions"><button type="button" className="button secondary" onClick={onClose}>Cancel</button><button className="button primary" disabled={save.isPending}>{sign > 0 ? 'Add' : 'Withdraw'}</button></div>
      </form>
    </Modal>
  )
}
