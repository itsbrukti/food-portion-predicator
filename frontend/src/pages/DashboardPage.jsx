import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import api from '../services/api'
import {
  UtensilsCrossed, TrendingUp, AlertCircle,
  Calendar, BrainCircuit, Loader2, ClipboardList, BarChart3, Cloud, RefreshCw
} from 'lucide-react'
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, Legend
} from 'recharts'

function StatCard({ icon: Icon, label, value, tone = 'leaf', sub }) {
  return (
    <div className="stat-card">
      <div className={`stat-card__icon stat-card__icon--${tone}`} aria-hidden="true">
        <Icon className="h-5 w-5" />
      </div>
      <div className="min-w-0">
        <p className="stat-card__value">
          {value === null || value === undefined ? '—' : value}
        </p>
        <p className="stat-card__label">{label}</p>
        {sub && <p className="stat-card__sub">{sub}</p>}
      </div>
    </div>
  )
}

export default function DashboardPage() {
  const [summary, setSummary] = useState(null)
  const [trends, setTrends] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [refreshing, setRefreshing] = useState(false)

  const fetchAll = useCallback(async (manual = false) => {
      if (manual) setRefreshing(true)
      else setLoading(true)
      setError('')
      try {
        const [sumRes, trendRes] = await Promise.all([
          api.get('/reports/summary'),
          api.get('/reports/demand-trends?days=14'),
        ])
        setSummary(sumRes.data)

        const byDate = {}

trendRes.data.forEach(r => {
  if (!byDate[r.date]) {
    byDate[r.date] = {
      date: r.date,
      sold: 0,
      prepared: 0,
      leftover: 0,
      hasUnknownPreparation: false,
    }
  }

  const day = byDate[r.date]

  day.sold += Number(r.total_sold || 0)

  if (r.total_prepared === null || r.total_prepared === undefined) {
    day.hasUnknownPreparation = true
  } else {
    day.prepared += Number(r.total_prepared)
  }

  if (r.leftover === null || r.leftover === undefined) {
    day.hasUnknownPreparation = true
  } else {
    day.leftover += Number(r.leftover)
  }
})

const dailyTrends = Object.values(byDate)
  .sort((a, b) => a.date.localeCompare(b.date))
  .slice(-14)
  .map(day => ({
    ...day,
    prepared: day.hasUnknownPreparation ? null : day.prepared,
    leftover: day.hasUnknownPreparation ? null : day.leftover,
  }))

setTrends(dailyTrends)
      } catch (e) {
        console.error('Could not load dashboard data.', e)
        setError('Dashboard data could not be loaded. Refresh the page to try again.')
      } finally {
        setLoading(false)
        setRefreshing(false)
      }
  }, [])

  useEffect(() => {
    fetchAll()
    const interval = window.setInterval(() => fetchAll(true), 30000)
    return () => window.clearInterval(interval)
  }, [fetchAll])

  if (loading) return (
    <div className="flex items-center justify-center h-64">
      <Loader2 className="h-8 w-8 animate-spin text-primary-600" aria-label="Loading dashboard" />
    </div>
  )

  return (
    <div className="dashboard-stack">
      <section className="dashboard-hero">
        <div className="dashboard-hero__content">
          <p className="dashboard-hero__kicker">Your kitchen planning board</p>
          <h1>Plan a smarter service.</h1>
          <p className="dashboard-hero__copy">
            Turn your menu, service history and local conditions into a clearer preparation plan.
          </p>
          <div className="flex flex-wrap gap-2">
            <Link to="/predict" className="btn-accent">
              <Calendar className="h-4 w-4" aria-hidden="true" />
              Create a forecast
            </Link>
            <button type="button" onClick={() => fetchAll(true)} disabled={refreshing} className="btn-secondary flex items-center gap-2">
              <RefreshCw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} /> Refresh
            </button>
          </div>
        </div>

        <div className="dashboard-hero__art" aria-hidden="true">
          <div className="serving-plate">
            <div className="serving-plate__center" />
          </div>
          <div className="hero-note">
            <Cloud className="h-4 w-4 text-amber-300" />
            Menu, weather and service history
          </div>
        </div>
      </section>

      {error && (
        <div className="dashboard-alert" role="alert">
          <AlertCircle className="mt-0.5 h-4 w-4 flex-shrink-0" aria-hidden="true" />
          <p className="m-0">{error}</p>
        </div>
      )}

      <section aria-labelledby="overview-heading">
        <div className="dashboard-section-heading mb-3">
          <div>
            <h2 id="overview-heading">Service overview</h2>
            <p>The numbers behind your current preparation decisions.</p>
          </div>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard icon={UtensilsCrossed} label="Active menu items" value={summary?.total_active_items} tone="leaf" />
          <StatCard icon={TrendingUp} label="Actual service records" value={summary?.total_records?.toLocaleString()} tone="blue"
            sub={summary?.date_range_start ? `${summary.date_range_start} to ${summary.date_range_end}` : 'No records yet'} />
          <StatCard icon={AlertCircle} label="Today's leftovers" tone="tomato"
            value={summary?.total_leftovers_today != null ? summary.total_leftovers_today.toFixed(1) : '—'} />
          <StatCard icon={BrainCircuit} label="Model MAE" tone="saffron"
            value={summary?.model_mae != null ? summary.model_mae.toFixed(2) : '—'}
            sub={summary?.model_version ? `v${summary.model_version}` : 'No model trained'} />
        </div>
      </section>

      <section className="card chart-card" aria-labelledby="trend-heading">
        <h2 id="trend-heading">Daily demand trend</h2>
        <p className="chart-card__description">
  Actual sales and available preparation/leftover history from the last 14 days.
  Missing preparation quantities are shown as unavailable.
</p>
        {trends.length > 0 ? (
          <ResponsiveContainer width="100%" height={270}>
            <LineChart data={trends} margin={{ top: 8, right: 12, left: -12, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 5" stroke="#e6ece7" vertical={false} />
              <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#65756f' }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fontSize: 11, fill: '#65756f' }} axisLine={false} tickLine={false} />
              <Tooltip />
              <Legend />
              <Line type="monotone" dataKey="sold" stroke="#2f725b" name="Sold" strokeWidth={2.5} dot={false} />
              <Line type="monotone" dataKey="prepared" stroke="#dfb94e" name="Prepared" strokeWidth={2} strokeDasharray="5 4" dot={false} />
              <Line type="monotone" dataKey="leftover" stroke="#b64e3d" name="Leftover" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <div className="empty-state">
            <div className="empty-state__icon" aria-hidden="true">
              <BarChart3 className="h-5 w-5" />
            </div>
            <h3>Your demand trend will appear here</h3>
            <p>Record actual sales after service to build a useful history.</p>
          </div>
        )}
      </section>

      <section aria-labelledby="actions-heading">
        <div className="dashboard-section-heading mb-3">
          <div>
            <h2 id="actions-heading">Choose your next step</h2>
            <p>Keep planning, service records and review in one place.</p>
          </div>
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          {[
            { to: '/predict', title: 'Create a forecast', desc: 'Estimate demand for an upcoming service.', icon: Calendar },
            { to: '/service-records', title: 'Record actual service', desc: 'Save what you prepared and sold.', icon: ClipboardList },
            { to: '/reports', title: 'Review performance', desc: 'Compare estimates with actual results.', icon: BarChart3 },
          ].map(({ to, title, desc, icon: Icon }) => (
            <Link key={to} to={to} className="action-card">
              <div>
                <h3 className="action-card__title">{title}</h3>
                <p className="action-card__description">{desc}</p>
              </div>
              <span className="action-card__icon" aria-hidden="true">
                <Icon className="h-[18px] w-[18px]" />
              </span>
            </Link>
          ))}
        </div>
      </section>
    </div>
  )
}
