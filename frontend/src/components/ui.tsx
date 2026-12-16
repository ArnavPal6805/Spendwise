/** Small shared UI primitives. */
import { useEffect, useRef, type ReactNode } from 'react'
import {
  ArrowLeftRight, Baby, BookOpen, Briefcase, Bus, Car, CircleHelp, Clapperboard, Coffee, Dog, Dumbbell, Fuel, Gamepad2,
  Gift, GraduationCap, HeartPulse, House, Landmark, LoaderCircle, Music, Plane, Receipt, RotateCcw, Shirt, ShoppingBag,
  ShoppingBasket, Smartphone, Tag, Utensils, Wallet, X, Zap, type LucideIcon,
} from 'lucide-react'
import type { Category } from '../lib/types'

export const CATEGORY_ICONS: Record<string, LucideIcon> = {
  'shopping-basket': ShoppingBasket, utensils: Utensils, car: Car, 'shopping-bag': ShoppingBag, receipt: Receipt,
  clapperboard: Clapperboard, 'heart-pulse': HeartPulse, plane: Plane, house: House, 'graduation-cap': GraduationCap,
  wallet: Wallet, 'rotate-ccw': RotateCcw, 'arrow-left-right': ArrowLeftRight, tag: Tag, 'circle-help': CircleHelp,
  coffee: Coffee, fuel: Fuel, smartphone: Smartphone, zap: Zap, music: Music, briefcase: Briefcase, baby: Baby, dog: Dog,
  shirt: Shirt, 'gamepad-2': Gamepad2, bus: Bus, 'book-open': BookOpen, landmark: Landmark, gift: Gift, dumbbell: Dumbbell,
}

export const CATEGORY_COLORS = ['#3f8f5f', '#c8742c', '#3a7cb8', '#8a63c7', '#c9a227', '#c2557a', '#d0513f', '#2f9a93', '#5b6fc7', '#6b8fb5', '#7aa83f', '#8c8a82']

export function CategoryIcon({ icon, size = 15 }: { icon?: string; size?: number }) {
  const Icon = (icon && CATEGORY_ICONS[icon]) || Tag
  return <Icon size={size} aria-hidden />
}

export function CategoryBadge({ category }: { category: Pick<Category, 'name' | 'color' | 'icon'> | null }) {
  if (!category) return <span className="badge muted"><i />Uncategorized</span>
  return <span className="badge"><i style={{ background: category.color }} />{category.name}</span>
}

export function Spinner({ label = 'Loading…' }: { label?: string }) {
  return <div className="loading" role="status"><LoaderCircle className="spin" size={18} />{label}</div>
}

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="empty-state">
      <div className="empty-graphic"><Wallet size={20} /></div>
      <strong>{title}</strong>
      {children && <p>{children}</p>}
      {action}
    </div>
  )
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <div className="error-banner" role="alert">
      <div><strong>Couldn't load this data</strong><p>{error instanceof Error ? error.message : 'Unknown error'}</p></div>
      {onRetry && <button className="button secondary" onClick={onRetry}>Retry</button>}
    </div>
  )
}

export function Panel({ title, subtitle, actions, children, className = '' }: {
  title?: ReactNode; subtitle?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string
}) {
  return (
    <section className={`panel ${className}`}>
      {(title || actions) && (
        <div className="panel-heading">
          <div>{title && <h2>{title}</h2>}{subtitle && <p>{subtitle}</p>}</div>
          {actions && <div className="panel-actions">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  )
}

export function Modal({ title, subtitle, onClose, children, wide = false }: {
  title: string; subtitle?: string; onClose: () => void; children: ReactNode; wide?: boolean
}) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    ref.current?.querySelector<HTMLElement>('input, select, textarea, button')?.focus()
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="modal-backdrop" onMouseDown={onClose}>
      <div ref={ref} className={`modal ${wide ? 'wide' : ''}`} role="dialog" aria-modal="true" aria-label={title} onMouseDown={e => e.stopPropagation()}>
        <div className="modal-heading">
          <div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>
          <button type="button" className="icon-button" onClick={onClose} aria-label="Close"><X size={16} /></button>
        </div>
        {children}
      </div>
    </div>
  )
}

export function ProgressBar({ percent, color, danger }: { percent: number; color?: string; danger?: boolean }) {
  return (
    <div className="progress-track" role="progressbar" aria-valuenow={Math.round(percent)} aria-valuemin={0} aria-valuemax={100}>
      <div className={`progress-fill ${danger ? 'over' : ''}`} style={{ width: `${Math.min(100, Math.max(0, percent))}%`, background: danger ? undefined : color }} />
    </div>
  )
}

export function Metric({ title, value, foot }: { title: string; value: string; foot?: ReactNode }) {
  return (
    <div className="metric-card">
      <div className="metric-top">{title}</div>
      <strong className="metric-value">{value}</strong>
      <div className="metric-foot">{foot}</div>
    </div>
  )
}
