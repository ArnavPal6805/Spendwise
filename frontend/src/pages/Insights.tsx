import { useState } from 'react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ArrowDownLeft, ArrowUpRight, LoaderCircle, PiggyBank, Send, Sparkles } from 'lucide-react'
import { useMoney } from '../auth/AuthContext'
import { Markdown } from '../components/Markdown'
import { errorText } from '../components/Toast'
import { Empty, ErrorState, Metric, Panel, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { currentMonth, monthLabel } from '../lib/format'
import { useAIStatus, useTrends } from '../lib/queries'
import { axisTick, chartTooltip } from './Dashboard'

const SUGGESTIONS = [
  'Where did most of my money go this month?',
  'How does this month compare with my average?',
  'Which subscriptions could I cut?',
  'Am I on track with my budgets and goals?',
]

export default function Insights() {
  const money = useMoney()
  const [range, setRange] = useState(6)
  const { data, isLoading, error, refetch } = useTrends(currentMonth(), range)

  return (
    <>
      <div className="page-heading">
        <div><div className="eyebrow">Patterns over time</div><h1>Insights</h1><p className="subtitle">Trends across months, plus answers to your own questions.</p></div>
        <div className="heading-actions">
          <div className="segmented">{[3, 6, 12].map(n => <button key={n} className={range === n ? 'active' : ''} onClick={() => setRange(n)}>{n} months</button>)}</div>
        </div>
      </div>
      <AskPanel />
      {isLoading ? <Spinner /> : error || !data ? <ErrorState error={error} onRetry={() => refetch()} /> : (
        <>
          <section className="metrics three">
            <Metric title="Average monthly income" value={money(data.averages.income)} icon={<ArrowDownLeft size={17} />} tone="green" foot="Across months with activity" />
            <Metric title="Average monthly spend" value={money(data.averages.expenses)} icon={<ArrowUpRight size={17} />} tone="purple" foot={`Last ${range} months`} />
            <Metric title="Average saved" value={money(data.averages.income - data.averages.expenses)} icon={<PiggyBank size={17} />} tone="blue"
              foot={data.averages.income ? `${Math.round(((data.averages.income - data.averages.expenses) / data.averages.income) * 100)}% of income` : '—'} />
          </section>
          <section className="chart-grid even">
            <Panel title="Income vs. spending" subtitle="Monthly totals">
              <ResponsiveContainer width="100%" height={280}>
                <BarChart data={data.monthly} margin={{ top: 10, right: 6, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--grid)" />
                  <XAxis dataKey="month" tickLine={false} axisLine={false} tick={axisTick} tickFormatter={m => monthLabel(m, money.locale, true)} />
                  <YAxis tickLine={false} axisLine={false} tick={axisTick} width={52} tickFormatter={v => money(v, { compact: true })} />
                  <Tooltip {...chartTooltip} formatter={(v, n) => [money(Number(v)), n === 'income' ? 'Income' : 'Spending']} labelFormatter={m => monthLabel(String(m), money.locale)} />
                  <Legend formatter={v => (v === 'income' ? 'Income' : 'Spending')} />
                  <Bar dataKey="income" fill="var(--green)" radius={[4, 4, 0, 0]} maxBarSize={28} />
                  <Bar dataKey="expenses" fill="var(--accent)" radius={[4, 4, 0, 0]} maxBarSize={28} />
                </BarChart>
              </ResponsiveContainer>
            </Panel>
            <Panel title="Category trends" subtitle="Your top categories, month by month">
              {data.categories.length ? (
                <ResponsiveContainer width="100%" height={280}>
                  <AreaChart data={data.category_series} margin={{ top: 10, right: 6, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--grid)" />
                    <XAxis dataKey="month" tickLine={false} axisLine={false} tick={axisTick} tickFormatter={m => monthLabel(m, money.locale, true)} />
                    <YAxis tickLine={false} axisLine={false} tick={axisTick} width={52} tickFormatter={v => money(v, { compact: true })} />
                    <Tooltip {...chartTooltip} formatter={v => money(Number(v))} labelFormatter={m => monthLabel(String(m), money.locale)} />
                    <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
                    {data.categories.map(c => <Area key={c.name} type="monotone" dataKey={c.name} stackId="1" stroke={c.color} fill={c.color} fillOpacity={0.35} />)}
                  </AreaChart>
                </ResponsiveContainer>
              ) : <Empty title="Not enough data yet" />}
            </Panel>
          </section>
          <Panel title="Month by month">
            <div className="table-wrap">
              <table>
                <thead><tr><th>Month</th><th className="amount-col">Income</th><th className="amount-col">Spending</th><th className="amount-col">Net</th><th className="amount-col">Savings rate</th></tr></thead>
                <tbody>{[...data.monthly].reverse().map(m => (
                  <tr key={m.month}>
                    <td>{monthLabel(m.month, money.locale)}</td>
                    <td className="amount-col">{money(m.income)}</td>
                    <td className="amount-col">{money(m.expenses)}</td>
                    <td className={`amount-col ${m.net < 0 ? 'neg' : 'pos'}`}>{money(m.net)}</td>
                    <td className="amount-col muted">{m.income ? `${Math.round((m.net / m.income) * 100)}%` : '—'}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          </Panel>
        </>
      )}
    </>
  )
}

function AskPanel() {
  const { data: status } = useAIStatus()
  const [question, setQuestion] = useState('')
  const [history, setHistory] = useState<{ q: string; a?: string; error?: string }[]>([])
  const [busy, setBusy] = useState(false)

  async function ask(q: string) {
    if (!q.trim() || busy) return
    setBusy(true); setQuestion('')
    setHistory(h => [{ q }, ...h])
    try {
      const { answer } = await api.post<{ answer: string }>('/ai/ask', { question: q })
      setHistory(h => [{ q, a: answer }, ...h.slice(1)])
    } catch (err) {
      setHistory(h => [{ q, error: errorText(err) }, ...h.slice(1)])
    } finally { setBusy(false) }
  }

  if (status && !status.enabled) {
    return (
      <Panel className="ask-panel disabled" title={<><Sparkles size={16} /> Ask SpendWise</>} subtitle="AI answers about your own spending">
        <p className="muted small">AI features are turned off on this server. Set <code>GEMINI_API_KEY</code> for the backend to ask questions in plain English and auto-categorise transactions.</p>
      </Panel>
    )
  }
  return (
    <Panel className="ask-panel" title={<><Sparkles size={16} /> Ask SpendWise</>} subtitle="Answers use a summary of your totals, categories, budgets and goals. Raw transaction descriptions are not sent.">
      <form className="ask-form" onSubmit={e => { e.preventDefault(); void ask(question) }}>
        <input value={question} onChange={e => setQuestion(e.target.value)} placeholder="Ask anything about your spending…" maxLength={1000} />
        <button className="button primary" disabled={busy || question.trim().length < 3} aria-label="Ask">{busy ? <LoaderCircle className="spin" size={16} /> : <Send size={16} />}</button>
      </form>
      {history.length === 0 && <div className="chips">{SUGGESTIONS.map(s => <button key={s} className="chip" onClick={() => void ask(s)}>{s}</button>)}</div>}
      {history.map((h, i) => (
        <div className="qa" key={history.length - i}>
          <div className="q">{h.q}</div>
          {h.a ? <Markdown text={h.a} /> : h.error ? <p className="neg small">{h.error}</p> : <p className="muted small"><LoaderCircle className="spin" size={14} /> Thinking…</p>}
        </div>
      ))}
    </Panel>
  )
}
