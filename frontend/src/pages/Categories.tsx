import { useState } from 'react'
import { Pencil, Play, Plus, Trash2 } from 'lucide-react'
import { errorText, useToast } from '../components/Toast'
import { CATEGORY_COLORS, CATEGORY_ICONS, CategoryBadge, CategoryIcon, ErrorState, Modal, Panel, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { useCategories, useCategoryUsage, useFinanceMutation, useRules } from '../lib/queries'
import type { Category, CategoryKind, Rule } from '../lib/types'

const KINDS: { kind: CategoryKind; label: string; hint: string }[] = [
  { kind: 'expense', label: 'Expenses', hint: 'Money out. Can have budgets.' },
  { kind: 'income', label: 'Income', hint: 'Money in.' },
  { kind: 'transfer', label: 'Transfers', hint: 'Moves between your own accounts. Left out of totals.' },
]

export default function Categories() {
  const toast = useToast()
  const { data: categories = [], isLoading, error, refetch } = useCategories()
  const { data: usage } = useCategoryUsage()
  const { data: rules = [] } = useRules()
  const [editing, setEditing] = useState<Partial<Category> | null>(null)
  const [ruleFilter, setRuleFilter] = useState('')
  const deleteCategory = useFinanceMutation((id: number) => api.del(`/categories/${id}`))
  const deleteRule = useFinanceMutation((id: number) => api.del(`/rules/${id}`))
  const rerun = useFinanceMutation(() => api.post<{ changed: number }>('/rules/apply', undefined, { only_uncategorized: false }))

  if (isLoading) return <Spinner />
  if (error) return <ErrorState error={error} onRetry={() => refetch()} />
  const filteredRules = rules.filter(r => !ruleFilter || r.pattern.includes(ruleFilter.toLowerCase()) || r.category.name.toLowerCase().includes(ruleFilter.toLowerCase()))

  return (
    <>
      <div className="page-heading">
        <div><div className="eyebrow">Your system, your rules</div><h1>Categories & rules</h1><p className="subtitle">Rules categorise new imports automatically. Manual and AI choices are never overwritten.</p></div>
        <div className="heading-actions"><button className="button primary" onClick={() => setEditing({ kind: 'expense', color: CATEGORY_COLORS[0], icon: 'tag' })}><Plus size={15} /> New category</button></div>
      </div>
      <section className="category-columns">
        {KINDS.map(({ kind, label, hint }) => (
          <Panel key={kind} title={label} subtitle={hint}>
            <div className="category-list">
              {categories.filter(c => c.kind === kind).map(c => (
                <div className="category-item" key={c.id}>
                  <span className="merchant-icon small" style={{ color: c.color, background: `${c.color}1f` }}><CategoryIcon icon={c.icon} size={13} /></span>
                  <div><strong>{c.name}</strong><small>{usage?.transactions[c.id] ?? 0} transactions · {usage?.rules[c.id] ?? 0} rules</small></div>
                  <button className="icon-button ghost" aria-label={`Edit ${c.name}`} onClick={() => setEditing(c)}><Pencil size={13} /></button>
                  <button className="icon-button ghost" aria-label={`Delete ${c.name}`} onClick={async () => {
                    if (!confirm(`Delete “${c.name}”? Its transactions become uncategorised and its rules and budgets are removed.`)) return
                    try { await deleteCategory.mutateAsync(c.id); toast('Category deleted.') } catch (err) { toast(errorText(err), 'error') }
                  }}><Trash2 size={13} /></button>
                </div>
              ))}
            </div>
          </Panel>
        ))}
      </section>
      <Panel title="Auto-categorisation rules" subtitle={`${rules.length} rules · lower priority numbers run first`}
        actions={<button className="button secondary small" disabled={rerun.isPending} onClick={async () => {
          try { const r = await rerun.mutateAsync(undefined); toast(`Rules re-applied: ${r.changed} transactions changed.`) } catch (err) { toast(errorText(err), 'error') }
        }}><Play size={13} /> Re-run on all transactions</button>}>
        <RuleForm categories={categories} />
        <div className="filters"><div className="search-box"><input placeholder="Filter rules…" value={ruleFilter} onChange={e => setRuleFilter(e.target.value)} /></div></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>When description</th><th>Pattern</th><th>Category</th><th>Priority</th><th /></tr></thead>
            <tbody>{filteredRules.map((r: Rule) => (
              <tr key={r.id}>
                <td className="muted-cell">{r.match_type === 'contains' ? 'contains' : r.match_type === 'starts_with' ? 'starts with' : 'matches regex'}</td>
                <td><code>{r.pattern}</code></td>
                <td><CategoryBadge category={r.category} /></td>
                <td className="muted-cell">{r.priority}</td>
                <td className="amount-col"><button className="icon-button ghost" aria-label={`Delete rule ${r.pattern}`} onClick={async () => { try { await deleteRule.mutateAsync(r.id) } catch (err) { toast(errorText(err), 'error') } }}><Trash2 size={13} /></button></td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </Panel>
      {editing && <CategoryForm initial={editing} onClose={() => setEditing(null)} />}
    </>
  )
}

function RuleForm({ categories }: { categories: Category[] }) {
  const toast = useToast()
  const [form, setForm] = useState({ pattern: '', match_type: 'contains', category_id: '', priority: '100' })
  const create = useFinanceMutation(() => api.post<{ applied: number }>('/rules', { ...form, category_id: Number(form.category_id), priority: Number(form.priority) }))
  return (
    <form className="rule-form" onSubmit={async e => {
      e.preventDefault()
      try { const r = await create.mutateAsync(undefined); toast(`Rule added and applied to ${r.applied} uncategorised transactions.`); setForm({ ...form, pattern: '' }) } catch (err) { toast(errorText(err), 'error') }
    }}>
      <select aria-label="Match type" value={form.match_type} onChange={e => setForm({ ...form, match_type: e.target.value })}>
        <option value="contains">Contains</option><option value="starts_with">Starts with</option><option value="regex">Regex</option>
      </select>
      <input aria-label="Pattern" required maxLength={200} placeholder="e.g. swiggy" value={form.pattern} onChange={e => setForm({ ...form, pattern: e.target.value })} />
      <select aria-label="Category" required value={form.category_id} onChange={e => setForm({ ...form, category_id: e.target.value })}>
        <option value="">Category…</option>{categories.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
      </select>
      <input aria-label="Priority" type="number" min="0" max="10000" value={form.priority} onChange={e => setForm({ ...form, priority: e.target.value })} title="Priority (lower runs first)" />
      <button className="button primary" disabled={create.isPending}><Plus size={14} /> Add rule</button>
    </form>
  )
}

function CategoryForm({ initial, onClose }: { initial: Partial<Category>; onClose: () => void }) {
  const toast = useToast()
  const [form, setForm] = useState({ name: initial.name ?? '', kind: initial.kind ?? 'expense', color: initial.color ?? CATEGORY_COLORS[0], icon: initial.icon ?? 'tag' })
  const save = useFinanceMutation(() => (initial.id ? api.patch(`/categories/${initial.id}`, form) : api.post('/categories', form)))
  return (
    <Modal title={initial.id ? 'Edit category' : 'New category'} onClose={onClose}>
      <form className="form" onSubmit={async e => { e.preventDefault(); try { await save.mutateAsync(undefined); toast('Category saved.'); onClose() } catch (err) { toast(errorText(err), 'error') } }}>
        <label>Name<input required maxLength={80} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} /></label>
        <label>Type<select value={form.kind} onChange={e => setForm({ ...form, kind: e.target.value as CategoryKind })}>{KINDS.map(k => <option key={k.kind} value={k.kind}>{k.label}</option>)}</select></label>
        <span className="field-label">Colour</span>
        <div className="color-row" role="radiogroup" aria-label="Colour">{CATEGORY_COLORS.map(c => <button type="button" key={c} role="radio" aria-checked={form.color === c} aria-label={c} className={`swatch ${form.color === c ? 'active' : ''}`} style={{ background: c }} onClick={() => setForm({ ...form, color: c })} />)}</div>
        <span className="field-label">Icon</span>
        <div className="icon-grid" role="radiogroup" aria-label="Icon">{Object.keys(CATEGORY_ICONS).map(name => <button type="button" key={name} role="radio" aria-checked={form.icon === name} aria-label={name} className={`icon-choice ${form.icon === name ? 'active' : ''}`} style={form.icon === name ? { color: form.color } : undefined} onClick={() => setForm({ ...form, icon: name })}><CategoryIcon icon={name} size={15} /></button>)}</div>
        <div className="modal-actions"><button type="button" className="button secondary" onClick={onClose}>Cancel</button><button className="button primary" disabled={save.isPending}>Save</button></div>
      </form>
    </Modal>
  )
}
