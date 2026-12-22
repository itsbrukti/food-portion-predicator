import { useState } from 'react'
import { Outlet, NavLink, useNavigate } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import {
  LayoutDashboard, CalendarCheck, UtensilsCrossed, ClipboardList,
  BarChart3, Settings, BrainCircuit, LogOut, ChefHat, Menu, X
} from 'lucide-react'

const navItems = [
  { to: '/', icon: LayoutDashboard, label: 'Dashboard' },
  { to: '/predict', icon: CalendarCheck, label: 'Forecast' },
  { to: '/menu', icon: UtensilsCrossed, label: 'Menu' },
  { to: '/service-records', icon: ClipboardList, label: 'Service records' },
  { to: '/reports', icon: BarChart3, label: 'Reports' },
  { to: '/model', icon: BrainCircuit, label: 'ML model' },
  { to: '/settings', icon: Settings, label: 'Settings' },
]

export default function Layout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [menuOpen, setMenuOpen] = useState(false)

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  return (
    <div className="app-shell">
      <aside id="main-navigation" className={`app-sidebar${menuOpen ? ' app-sidebar--open' : ''}`}>
        <div className="brand-lockup">
          <div className="brand-mark" aria-hidden="true">
            <ChefHat className="h-6 w-6" />
          </div>
          <div>
            <p className="brand-name">Smart Food Prep</p>
            <p className="brand-caption">Kitchen planning</p>
          </div>
        </div>

        <p className="sidebar-section-label">Workspace</p>
        <nav className="sidebar-nav" aria-label="Main navigation">
          {navItems.map(({ to, icon: Icon, label }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              onClick={() => setMenuOpen(false)}
              className={({ isActive }) =>
                `sidebar-link${isActive ? ' sidebar-link--active' : ''}`
              }
            >
              <Icon className="h-[18px] w-[18px] flex-shrink-0" aria-hidden="true" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-profile">
          <div className="profile-avatar" aria-hidden="true">
            {user?.username?.charAt(0) || 'U'}
          </div>
          <div className="profile-copy">
            <p>{user?.username}</p>
            <span>{user?.role}</span>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="sidebar-logout"
            aria-label="Sign out"
            title="Sign out"
          >
            <LogOut className="h-[18px] w-[18px]" aria-hidden="true" />
          </button>
        </div>
      </aside>

      {menuOpen && (
        <button
          type="button"
          className="sidebar-scrim"
          aria-label="Close navigation"
          onClick={() => setMenuOpen(false)}
        />
      )}

      <div className="app-main">
        <header className="mobile-topbar">
          <div className="mobile-topbar__brand">
            <ChefHat className="h-5 w-5" aria-hidden="true" />
            <span>Smart Food Prep</span>
          </div>
          <button
            type="button"
            className="mobile-menu-button"
            aria-label={menuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={menuOpen}
            aria-controls="main-navigation"
            onClick={() => setMenuOpen(open => !open)}
          >
            {menuOpen
              ? <X className="h-5 w-5" aria-hidden="true" />
              : <Menu className="h-5 w-5" aria-hidden="true" />}
          </button>
        </header>
        <main className="main-scroll">
          <div className="page-container">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
