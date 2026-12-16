import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  Bell, CalendarClock, CircleAlert, CreditCard, FileUp, Info, LayoutDashboard, LogOut, Menu, Moon, PiggyBank, Settings,
  Sparkles, Sun, Tags, Target, TriangleAlert, Upload, Wallet, X,
} from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import { useNotifications } from '../lib/queries'
import { ImportDialog } from './ImportDialog'

const NAV = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/transactions', label: 'Transactions', icon: CreditCard },
  { to: '/insights', label: 'Insights', icon: Sparkles },
  { to: '/budgets', label: 'Budgets', icon: PiggyBank },
  { to: '/goals', label: 'Goals', icon: Target },
  { to: '/subscriptions', label: 'Subscriptions', icon: CalendarClock },
]
const MANAGE = [
  { to: '/categories', label: 'Categories & rules', icon: Tags },
  { to: '/imports', label: 'Imports', icon: Upload },
  { to: '/settings', label: 'Settings', icon: Settings },
]

function useTheme() {
  const [theme, setTheme] = useState<'dark' | 'light'>(() =>
    (localStorage.getItem('spendwise.theme') as 'dark' | 'light' | null)
      ?? (window.matchMedia?.('(prefers-color-scheme: light)').matches ? 'light' : 'dark'))
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('spendwise.theme', theme)
  }, [theme])
  return [theme, () => setTheme(t => (t === 'dark' ? 'light' : 'dark'))] as const
}

function initials(name: string) {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map(p => p[0]!.toUpperCase()).join('') || '?'
}

export function Layout() {
  const { user, logout } = useAuth()
  const [theme, toggleTheme] = useTheme()
  const [importing, setImporting] = useState(false)
  const [navOpen, setNavOpen] = useState(false)
  const location = useLocation()
  useEffect(() => setNavOpen(false), [location.pathname])
  const current = [...NAV, ...MANAGE].find(n => (n.to === '/' ? location.pathname === '/' : location.pathname.startsWith(n.to)))

  return (
    <div className="app-shell">
      <aside className={`sidebar ${navOpen ? 'open' : ''}`}>
        <Link to="/" className="brand"><div className="brand-icon"><Wallet size={19} /></div><span>spend<span className="brand-accent">wise</span></span></Link>
        <div className="nav-label">Money</div>
        <nav>{NAV.map(({ to, label, icon: Icon, end }) => <NavLink key={to} to={to} end={end} className="nav-item"><Icon size={17} />{label}</NavLink>)}</nav>
        <div className="nav-label">Manage</div>
        <nav>{MANAGE.map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} className="nav-item"><Icon size={17} />{label}</NavLink>)}</nav>
        <div className="sidebar-bottom">
          <div className="profile">
            <div className="avatar">{initials(user?.name ?? '')}</div>
            <div><strong>{user?.name}</strong><span>{user?.email}</span></div>
            <button className="icon-button ghost" title="Sign out" aria-label="Sign out" onClick={logout}><LogOut size={16} /></button>
          </div>
        </div>
      </aside>
      {navOpen && <div className="sidebar-scrim" onClick={() => setNavOpen(false)} />}
      <main className="main">
        <header className="topbar">
          <div className="row">
            <button className="icon-button mobile-only" aria-label="Open menu" onClick={() => setNavOpen(true)}><Menu size={18} /></button>
            <div className="breadcrumb">SpendWise <span>/</span> <strong>{current?.label ?? 'Page'}</strong></div>
          </div>
          <div className="top-actions">
            <button className="button primary small" aria-label="Import" title="Import a statement" onClick={() => setImporting(true)}><FileUp size={15} /><span className="hide-sm">Import</span></button>
            <button className="icon-button" onClick={toggleTheme} aria-label="Toggle theme" title="Toggle theme">{theme === 'dark' ? <Sun size={17} /> : <Moon size={17} />}</button>
            <NotificationsMenu />
          </div>
        </header>
        <div className="page-content"><Outlet context={{ openImport: () => setImporting(true) }} /></div>
      </main>
      {importing && <ImportDialog onClose={() => setImporting(false)} />}
    </div>
  )
}

function NotificationsMenu() {
  const { data = [] } = useNotifications()
  const [open, setOpen] = useState(false)
  const [seen, setSeen] = useState<string[]>(() => JSON.parse(localStorage.getItem('spendwise.seen') ?? '[]'))
  const ref = useRef<HTMLDivElement>(null)
  const navigate = useNavigate()
  const unseen = data.filter(n => !seen.includes(n.id)).length

  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false)
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])
  function toggle() {
    if (!open) {
      const ids = data.map(n => n.id)
      setSeen(ids)
      localStorage.setItem('spendwise.seen', JSON.stringify(ids))
    }
    setOpen(!open)
  }
  const icon = { danger: <CircleAlert size={15} />, warning: <TriangleAlert size={15} />, info: <Info size={15} /> }
  return (
    <div className="menu-anchor" ref={ref}>
      <button className="icon-button" aria-label={`Notifications (${unseen} new)`} onClick={toggle}>
        <Bell size={17} />{unseen > 0 && <i className="dot">{unseen}</i>}
      </button>
      {open && (
        <div className="dropdown notifications">
          <div className="dropdown-head"><strong>Notifications</strong><button className="icon-button ghost" aria-label="Close" onClick={() => setOpen(false)}><X size={14} /></button></div>
          {data.length === 0 ? <p className="dropdown-empty">You're all caught up.</p> : data.map(n => (
            <button key={n.id} className={`notification ${n.severity}`} onClick={() => { setOpen(false); navigate(n.link) }}>
              <span className="notification-icon">{icon[n.severity]}</span>
              <span><strong>{n.title}</strong><small>{n.body}</small></span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
