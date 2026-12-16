import { CalendarClock, CalendarRange, EyeOff, RefreshCw, Repeat, RotateCcw } from 'lucide-react'
import { useMoney } from '../auth/AuthContext'
import { errorText, useToast } from '../components/Toast'
import { Empty, ErrorState, Metric, Panel, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { daysUntil, formatDate } from '../lib/format'
import { useFinanceMutation, useSubscriptions } from '../lib/queries'
import type { Subscription } from '../lib/types'

const PER_YEAR: Record<Subscription['cadence'], number> = { weekly: 52, monthly: 12, quarterly: 4, annual: 1 }
const UNIT: Record<Subscription['cadence'], string> = { weekly: 'week', monthly: 'month', quarterly: 'quarter', annual: 'year' }

export default function Subscriptions() {
  const money = useMoney()
  const toast = useToast()
  const { data: subs = [], isLoading, error, refetch } = useSubscriptions()
  const update = useFinanceMutation(({ id, status }: { id: number; status: Subscription['status'] }) => api.patch(`/subscriptions/${id}`, { status }))
  const rescan = useFinanceMutation(() => api.post<{ detected: number }>('/subscriptions/rescan'))
  const active = subs.filter(s => s.status === 'active')
  const yearly = active.reduce((sum, s) => sum + s.typical_amount * PER_YEAR[s.cadence], 0)
  const nextUp = [...active].sort((a, b) => a.next_expected.localeCompare(b.next_expected))[0]

  const act = async (id: number, status: Subscription['status'], message: string) => {
    try { await update.mutateAsync({ id, status }); toast(message) } catch (err) { toast(errorText(err), 'error') }
  }
  return (
    <>
      <div className="page-heading">
        <div><div className="eyebrow">Recurring charges</div><h1>Subscriptions</h1><p className="subtitle">Detected automatically from charges with a regular schedule and a stable amount.</p></div>
        <div className="heading-actions"><button className="button secondary" disabled={rescan.isPending} onClick={async () => { try { const r = await rescan.mutateAsync(undefined); toast(`Found ${r.detected} recurring charges.`) } catch (err) { toast(errorText(err), 'error') } }}><RefreshCw size={15} /> Rescan</button></div>
      </div>
      {isLoading ? <Spinner /> : error ? <ErrorState error={error} onRetry={() => refetch()} /> : subs.length === 0 ? (
        <Panel><Empty title="No recurring charges detected yet">Detection needs at least three charges from the same merchant at a regular interval (two for annual plans). Import a few months of statements.</Empty></Panel>
      ) : (
        <>
          <section className="metrics three">
            <Metric title="Active subscriptions" value={String(active.length)} icon={<CalendarClock size={17} />} tone="purple" foot={`${subs.length - active.length} inactive`} />
            <Metric title="Monthly cost" value={money(yearly / 12)} icon={<Repeat size={17} />} tone="orange" foot="Averaged across cadences" />
            <Metric title="Yearly cost" value={money(yearly)} icon={<CalendarRange size={17} />} tone="blue" foot={nextUp ? `Next: ${nextUp.merchant} on ${formatDate(nextUp.next_expected, money.locale)}` : ''} />
          </section>
          <Panel>
            <div className="subscription-grid">
              {subs.map(s => {
                const days = daysUntil(s.next_expected)
                return (
                  <div className={`subscription-card ${s.status}`} key={s.id}>
                    <div className="subscription-logo">{s.merchant.slice(0, 1).toUpperCase()}</div>
                    <div className="subscription-info">
                      <strong>{s.merchant}</strong>
                      <span>{s.cadence} · {s.occurrence_count} charges · last {formatDate(s.last_charge, money.locale)}</span>
                      <small className={s.status === 'active' && days >= 0 && days <= 7 ? 'warn' : ''}>
                        {s.status === 'active' ? (days >= 0 ? `Next charge ${days === 0 ? 'today' : `in ${days} day${days === 1 ? '' : 's'}`}` : 'Charge overdue') : 'No recent charge: probably cancelled'}
                      </small>
                    </div>
                    <div className="subscription-side">
                      <strong className="subscription-price">{money(s.typical_amount)}<small> / {UNIT[s.cadence]}</small></strong>
                      <button className="button ghost small" onClick={() => act(s.id, 'dismissed', `${s.merchant} hidden. It won't appear again.`)} title="Not a subscription"><EyeOff size={13} /> Hide</button>
                      {s.status === 'inactive' && <button className="button ghost small" onClick={() => act(s.id, 'active', 'Marked active.')}><RotateCcw size={13} /> Active</button>}
                    </div>
                  </div>
                )
              })}
            </div>
          </Panel>
        </>
      )}
    </>
  )
}
