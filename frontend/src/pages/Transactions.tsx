import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ChevronLeft, ChevronRight, Download, Filter, Plus, Search, Sparkles, X } from 'lucide-react'
import { useMoney } from '../auth/AuthContext'
import { TransactionTable } from '../components/TransactionTable'
import { errorText, useToast } from '../components/Toast'
import { Empty, ErrorState, Modal, Panel, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { useAccounts, useAIStatus, useCategories, useFinanceMutation, useTransactions } from '../lib/queries'

const FILTER_KEYS = ['search', 'category', 'account_id', 'kind', 'start_date', 'end_date', 'min_amount', 'max_amount', 'duplicates_only', 'sort', 'order', 'page'] as const

function useDebounced<T>(value: T, ms = 300) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => { const t = setTimeout(() => setDebounced(value), ms); return () => clearTimeout(t) }, [value, ms])
  return debounced
}

export default function Transactions() {
  const [params, setParams] = useSearchParams()
  const toast = useToast()
  const money = useMoney()
  const { data: categories = [] } = useCategories()
  const { data: accounts = [] } = useAccounts()
  const { data: ai } = useAIStatus()
  const [searchText, setSearchText] = useState(params.get('search') ?? '')
  const search = useDebounced(searchText)
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [bulkCategory, setBulkCategory] = useState('')
  const [adding, setAdding] = useState(false)

  const filters = useMemo(() => {
    const f: Record<string, string> = {}
    for (const key of FILTER_KEYS) { const v = params.get(key); if (v) f[key] = v }
    return f
  }, [params])
  const set = (key: string, value: string | null) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value); else next.delete(key)
    if (key !== 'page') next.delete('page')
    setParams(next, { replace: true })
    setSelected(new Set())
  }
  useEffect(() => { if ((params.get('search') ?? '') !== search) set('search', search || null) }, [search]) // eslint-disable-line react-hooks/exhaustive-deps

  const page = Number(filters.page ?? 1)
  const query = { ...filters, page, page_size: 25 }
  const { data, isLoading, error, refetch, isFetching } = useTransactions(query)
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1
  const activeFilters = Object.keys(filters).filter(k => !['sort', 'order', 'page', 'search'].includes(k)).length

  const bulk = useFinanceMutation((categoryId: number | null) => api.post<{ updated: number }>('/transactions/bulk-categorize', { ids: [...selected], category_id: categoryId }))
  const aiCategorize = useFinanceMutation(() => api.post<{ reviewed: number; categorized: number; rules_created: number }>('/ai/categorize'))

  return (
    <>
      <div className="page-heading">
        <div><div className="eyebrow">Every transaction, searchable</div><h1>Transactions</h1><p className="subtitle">Click any row to recategorise, add notes or exclude it from totals.</p></div>
        <div className="heading-actions">
          {ai?.enabled && filters.category === 'none' && (
            <button className="button secondary" disabled={aiCategorize.isPending} onClick={async () => {
              try {
                const r = await aiCategorize.mutateAsync(undefined)
                toast(`AI categorised ${r.categorized} of ${r.reviewed} transactions and created ${r.rules_created} rules.`)
              } catch (err) { toast(errorText(err), 'error') }
            }}><Sparkles size={15} /> {aiCategorize.isPending ? 'Categorising…' : 'Categorise with AI'}</button>
          )}
          <button className="button secondary" onClick={() => api.download('/transactions/export.csv', filters, 'spendwise.csv').catch(err => toast(errorText(err), 'error'))}><Download size={15} /> Export CSV</button>
          <button className="button primary" onClick={() => setAdding(true)}><Plus size={15} /> Add</button>
        </div>
      </div>
      <Panel>
        <div className="filters">
          <div className="search-box"><Search size={15} /><input placeholder="Search merchant, description or notes…" value={searchText} onChange={e => setSearchText(e.target.value)} />{searchText && <button aria-label="Clear search" onClick={() => setSearchText('')}><X size={14} /></button>}</div>
          <select aria-label="Category" value={filters.category ?? ''} onChange={e => set('category', e.target.value || null)}>
            <option value="">All categories</option>
            <option value="none">Uncategorized</option>
            {categories.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <select aria-label="Type" value={filters.kind ?? ''} onChange={e => set('kind', e.target.value || null)}>
            <option value="">Money in & out</option><option value="expense">Money out</option><option value="income">Money in</option>
          </select>
          {accounts.length > 1 && (
            <select aria-label="Account" value={filters.account_id ?? ''} onChange={e => set('account_id', e.target.value || null)}>
              <option value="">All accounts</option>{accounts.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
          )}
          <input type="date" aria-label="From date" value={filters.start_date ?? ''} onChange={e => set('start_date', e.target.value || null)} />
          <input type="date" aria-label="To date" value={filters.end_date ?? ''} onChange={e => set('end_date', e.target.value || null)} />
          <select aria-label="Sort" value={`${filters.sort ?? 'date'}:${filters.order ?? 'desc'}`} onChange={e => { const [s, o] = e.target.value.split(':'); const n = new URLSearchParams(params); n.set('sort', s); n.set('order', o); n.delete('page'); setParams(n, { replace: true }) }}>
            <option value="date:desc">Newest first</option><option value="date:asc">Oldest first</option>
            <option value="amount:desc">Largest amount</option><option value="amount:asc">Smallest amount</option><option value="merchant:asc">Merchant A–Z</option>
          </select>
          <button className={`button ${filters.duplicates_only ? 'primary' : 'secondary'}`} onClick={() => set('duplicates_only', filters.duplicates_only ? null : 'true')}><Filter size={14} /> Duplicates</button>
          {(activeFilters > 0 || searchText) && <button className="button ghost" onClick={() => { setSearchText(''); setParams(new URLSearchParams(), { replace: true }) }}>Clear filters</button>}
        </div>

        {selected.size > 0 && (
          <div className="bulk-bar">
            <strong>{selected.size} selected</strong>
            <select value={bulkCategory} onChange={e => setBulkCategory(e.target.value)} aria-label="Bulk category">
              <option value="">Choose category…</option><option value="none">Uncategorized</option>
              {categories.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
            <button className="button primary small" disabled={!bulkCategory || bulk.isPending} onClick={async () => {
              try { const r = await bulk.mutateAsync(bulkCategory === 'none' ? null : Number(bulkCategory)); toast(`Updated ${r.updated} transactions.`); setSelected(new Set()) } catch (err) { toast(errorText(err), 'error') }
            }}>Apply</button>
            <button className="button ghost small" onClick={() => setSelected(new Set())}>Cancel</button>
          </div>
        )}

        {isLoading ? <Spinner /> : error ? <ErrorState error={error} onRetry={() => refetch()} /> : data && data.items.length ? (
          <>
            <TransactionTable txs={data.items} selectable selected={selected}
              onToggle={id => setSelected(s => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n })}
              onToggleAll={() => setSelected(s => (data.items.every(t => s.has(t.id)) ? new Set() : new Set(data.items.map(t => t.id))))} />
            <div className="pagination">
              <span className="muted">{data.total.toLocaleString(money.locale)} transactions{isFetching ? ' · updating…' : ''}</span>
              <div className="row">
                <button className="icon-button" disabled={page <= 1} onClick={() => set('page', String(page - 1))} aria-label="Previous page"><ChevronLeft size={16} /></button>
                <span>Page {page} of {pages}</span>
                <button className="icon-button" disabled={page >= pages} onClick={() => set('page', String(page + 1))} aria-label="Next page"><ChevronRight size={16} /></button>
              </div>
            </div>
          </>
        ) : <Empty title="No transactions match">Try clearing filters, or import a statement.</Empty>}
      </Panel>
      {adding && <AddTransaction onClose={() => setAdding(false)} />}
    </>
  )
}

function AddTransaction({ onClose }: { onClose: () => void }) {
  const toast = useToast()
  const money = useMoney()
  const { data: categories = [] } = useCategories()
  const { data: accounts = [] } = useAccounts()
  const [form, setForm] = useState({ transaction_date: new Date().toISOString().slice(0, 10), description: '', amount: '', direction: 'out', category_id: '', account_id: '', notes: '' })
  const create = useFinanceMutation(() => api.post('/transactions', {
    transaction_date: form.transaction_date, description: form.description,
    amount: Math.abs(Number(form.amount)) * (form.direction === 'out' ? 1 : -1),
    category_id: form.category_id ? Number(form.category_id) : null, account_id: form.account_id ? Number(form.account_id) : null,
    notes: form.notes || null,
  }))
  const upd = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setForm({ ...form, [k]: e.target.value })
  return (
    <Modal title="Add a transaction" subtitle="For cash spending or anything missing from your statements." onClose={onClose}>
      <form className="form" onSubmit={async e => {
        e.preventDefault()
        try { await create.mutateAsync(undefined); toast('Transaction added.'); onClose() } catch (err) { toast(errorText(err), 'error') }
      }}>
        <div className="segmented">
          <button type="button" className={form.direction === 'out' ? 'active' : ''} onClick={() => setForm({ ...form, direction: 'out' })}>Money out</button>
          <button type="button" className={form.direction === 'in' ? 'active' : ''} onClick={() => setForm({ ...form, direction: 'in' })}>Money in</button>
        </div>
        <label>Description<input required maxLength={500} value={form.description} onChange={upd('description')} placeholder="e.g. Chai with team" /></label>
        <div className="form-row">
          <label>Amount ({money.currency})<input required type="number" min="0.01" step="0.01" value={form.amount} onChange={upd('amount')} /></label>
          <label>Date<input required type="date" value={form.transaction_date} onChange={upd('transaction_date')} /></label>
        </div>
        <div className="form-row">
          <label>Category<select value={form.category_id} onChange={upd('category_id')}><option value="">Auto (use rules)</option>{categories.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
          <label>Account<select value={form.account_id} onChange={upd('account_id')}><option value="">None</option>{accounts.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}</select></label>
        </div>
        <label>Notes<textarea rows={2} value={form.notes} onChange={upd('notes')} /></label>
        <div className="modal-actions"><button type="button" className="button secondary" onClick={onClose}>Cancel</button><button className="button primary" disabled={create.isPending}>Add transaction</button></div>
      </form>
    </Modal>
  )
}
