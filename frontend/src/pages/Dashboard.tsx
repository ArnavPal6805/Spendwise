import { useState } from 'react'
import { Link, useOutletContext } from 'react-router-dom'
import { Bar, CartesianGrid, Cell, ComposedChart, Line, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Activity, ArrowDownLeft, ArrowUpRight, CircleAlert, CircleCheck, FileUp, TrendingUp } from 'lucide-react'
import { useMoney } from '../auth/AuthContext'
import { MonthPicker } from '../components/MonthPicker'
import { TransactionTable } from '../components/TransactionTable'
import { CategoryIcon, Empty, ErrorState, Metric, Panel, ProgressBar, Spinner } from '../components/ui'
import { currentMonth, formatDate, formatPercent, monthEnd, monthLabel } from '../lib/format'
import { useOverview, useTransactions } from '../lib/queries'

export const chartTooltip = {
  contentStyle: { background: 'var(--surface-2)', border: '1px solid var(--border)', borderRadius: 10, color: 'var(--text)', fontSize: 12 },
  itemStyle: { color: 'var(--text)' },
  labelStyle: { color: 'var(--text-muted)' },
}
export const axisTick = { fill: 'var(--text-faint)', fontSize: 11 }

export default function Dashboard() {
  const [month, setMonth] = useState(currentMonth())
  const money = useMoney()
  const { openImport } = useOutletContext<{ openImport: () => void }>()
  const { data: o, isLoading, error, refetch } = useOverview(month)
  const recent = useTransactions({ start_date: `${month}-01`, end_date: monthEnd(month), page_size: 6 })

  if (isLoading) return <Spinner />
  if (error || !o) return <ErrorState error={error} onRetry={() => refetch()} />

  const heading = (
    <div className="page-heading">
      <div><div className="eyebrow">Your money, in focus</div><h1>Financial overview</h1><p className="subtitle">{monthLabel(month, money.locale)} at a glance.</p></div>
      <div className="heading-actions"><MonthPicker month={month} onChange={setMonth} /></div>
    </div>
  )

  if (o.total_transactions === 0) {
    return (
      <>{heading}
        <Panel className="onboarding">
          <Empty title="Import your first statement" action={<button className="button primary" onClick={openImport}><FileUp size={16} /> Import a CSV statement</button>}>
            Export a CSV from your bank or card provider. SpendWise detects the columns, categorises every transaction,
            skips duplicates and finds your subscriptions automatically.
          </Empty>
        </Panel>
      </>
    )
  }

  const change = o.expense_change_percent
  const recentTxs = recent.data?.items ?? []
  return (
    <>
      {heading}
      <section className="metrics">
        <Metric title="Spent" value={money(o.expenses)} icon={<ArrowUpRight size={17} />} tone="purple"
          foot={change === null ? 'No data for last month' : <span className={change > 0 ? 'neg' : 'pos'}>{change > 0 ? '▲' : '▼'} {Math.abs(change)}% vs last month</span>} />
        <Metric title="Received" value={money(o.income)} icon={<ArrowDownLeft size={17} />} tone="green" foot={`${o.transaction_count} transactions this month`} />
        <Metric title="Net cash flow" value={money(o.net)} icon={<Activity size={17} />} tone="blue"
          foot={o.savings_rate === null ? 'No income recorded' : <span className={o.savings_rate < 0 ? 'neg' : 'pos'}>Savings rate {formatPercent(o.savings_rate)}</span>} />
        {o.forecast_expenses !== null
          ? <Metric title="Month-end forecast" value={money(o.forecast_expenses)} icon={<TrendingUp size={17} />} tone="orange" foot="Projected from your daily run-rate" />
          : <Metric title="Largest category" value={o.category_spend[0]?.name ?? '—'} icon={<TrendingUp size={17} />} tone="orange" foot={o.category_spend[0] ? `${money(o.category_spend[0].amount)} · ${o.category_spend[0].share}% of spend` : ''} />}
      </section>

      <section className="chart-grid">
        <Panel title="Spending over time" subtitle="Daily spend (bars) and running total (line)">
          {o.expenses > 0 ? (
            <ResponsiveContainer width="100%" height={260}>
              <ComposedChart data={o.daily_spend} margin={{ top: 10, right: 6, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--grid)" />
                <XAxis dataKey="day" tickLine={false} axisLine={false} tick={axisTick} interval="preserveStartEnd" />
                <YAxis yAxisId="d" tickLine={false} axisLine={false} tick={axisTick} width={48} tickFormatter={v => money(v, { compact: true })} />
                <YAxis yAxisId="c" orientation="right" hide />
                <Tooltip {...chartTooltip} formatter={(v, n) => [money(Number(v)), n === 'cumulative' ? 'Month to date' : 'That day']} labelFormatter={d => `Day ${d}`} />
                <Bar yAxisId="d" dataKey="amount" fill="var(--accent)" radius={[4, 4, 0, 0]} maxBarSize={14} />
                <Line yAxisId="c" dataKey="cumulative" stroke="var(--blue)" strokeWidth={2} dot={false} type="monotone" />
              </ComposedChart>
            </ResponsiveContainer>
          ) : <Empty title="No spending this month" />}
        </Panel>
        <Panel title="Where it went" subtitle="Spending by category" actions={<Link className="link" to="/insights">Trends ↗</Link>}>
          {o.category_spend.length ? (
            <>
              <div className="donut-wrap">
                <ResponsiveContainer width="100%" height={176}>
                  <PieChart>
                    <Pie data={o.category_spend} dataKey="amount" nameKey="name" innerRadius={56} outerRadius={78} paddingAngle={2} stroke="none">
                      {o.category_spend.map(c => <Cell key={c.name} fill={c.color} />)}
                    </Pie>
                    <Tooltip {...chartTooltip} formatter={v => money(Number(v))} />
                  </PieChart>
                </ResponsiveContainer>
                <div className="donut-center"><strong>{money(o.expenses, { compact: true })}</strong><span>total spend</span></div>
              </div>
              <div className="category-legend">
                {o.category_spend.slice(0, 6).map(c => (
                  <Link className="category-row" key={c.name} to={`/transactions?category=${c.id ?? 'none'}&start_date=${month}-01`}>
                    <span className="category-name"><i style={{ background: c.color }} /><CategoryIcon icon={c.icon} size={13} />{c.name}</span>
                    <span className="muted">{c.share}%</span>
                    <strong>{money(c.amount)}</strong>
                  </Link>
                ))}
              </div>
            </>
          ) : <Empty title="No categories yet" />}
        </Panel>
      </section>

      <section className="lower-grid">
        <Panel title="Recent transactions" subtitle={`Latest activity in ${monthLabel(month, money.locale)}`} actions={<Link className="link" to="/transactions">See all ↗</Link>}>
          {recentTxs.length ? <TransactionTable txs={recentTxs} compact /> : <Empty title="No transactions this month" />}
        </Panel>
        <div className="stack">
          <Panel title="Signals" subtitle="Things worth a closer look">
            {o.unusual_transactions.length === 0 && o.uncategorized_count === 0 && o.duplicate_candidates === 0 ? (
              <div className="empty-alert"><div className="calm-icon"><CircleCheck size={20} /></div><strong>Nothing unusual</strong><span>No outliers, duplicates or uncategorised transactions.</span></div>
            ) : (
              <div className="signal-list">
                {o.unusual_transactions.slice(0, 3).map(u => (
                  <div className="alert-item" key={u.id}>
                    <div className="alert-icon"><CircleAlert size={16} /></div>
                    <div className="alert-copy"><strong>{u.merchant}</strong><span>{u.category} · {formatDate(u.date, money.locale)}</span>
                      <small>{money(u.amount)} vs. a typical {money(u.historical_average)}</small></div>
                  </div>
                ))}
                {o.uncategorized_count > 0 && <Link className="signal-link" to="/transactions?category=none">{o.uncategorized_count} uncategorised transactions →</Link>}
                {o.duplicate_candidates > 0 && <Link className="signal-link" to="/transactions?duplicates_only=true">{o.duplicate_candidates} possible duplicates →</Link>}
              </div>
            )}
          </Panel>
          <Panel title="Budgets" subtitle={o.budgets.length ? 'Closest to the limit first' : undefined} actions={<Link className="link" to="/budgets">Manage ↗</Link>}>
            {o.budgets.length ? o.budgets.slice(0, 4).map(b => (
              <div className="mini-budget" key={b.id}>
                <div className="row spread"><span>{b.category}</span><span className={b.percent > 100 ? 'neg' : 'muted'}>{money(b.spent)} / {money(b.limit)}</span></div>
                <ProgressBar percent={b.percent} color={b.color} danger={b.percent > 100} />
              </div>
            )) : <p className="muted small">No budgets for this month yet.</p>}
          </Panel>
          {o.top_merchants.length > 0 && (
            <Panel title="Top merchants">
              <ol className="rank-list">{o.top_merchants.map(m => <li key={m.merchant}><span>{m.merchant}</span><strong>{money(m.amount)}</strong></li>)}</ol>
            </Panel>
          )}
        </div>
      </section>
    </>
  )
}
