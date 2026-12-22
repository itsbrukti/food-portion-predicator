import { useCallback, useEffect, useMemo, useState } from 'react'
import { BarChart3, Download, Loader2, RefreshCw, AlertCircle } from 'lucide-react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Legend,
} from 'recharts'
import api from '../services/api'

function Metric({ label, value, detail }) {
  return (
    <div className="card">
      <p className="text-sm text-gray-500">{label}</p>
      <p className="mt-2 text-3xl font-bold">{value}</p>
      {detail && <p className="mt-1 text-xs text-gray-500">{detail}</p>}
    </div>
  )
}

export default function ReportsPage() {
  const [accuracy, setAccuracy] = useState([])
  const [trends, setTrends] = useState([])
  const [summary, setSummary] = useState(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')

  const loadReports = useCallback(async (manual = false) => {
    if (manual) setRefreshing(true)
    else setLoading(true)
    setError('')
    try {
      const [summaryResponse, accuracyResponse, trendsResponse] = await Promise.all([
        api.get('/reports/summary'),
        api.get('/reports/prediction-accuracy?days=90'),
        api.get('/reports/demand-trends?days=30'),
      ])
      setSummary(summaryResponse.data || null)
      setAccuracy(Array.isArray(accuracyResponse.data) ? accuracyResponse.data : [])
      setTrends(Array.isArray(trendsResponse.data) ? trendsResponse.data : [])
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not load reports. Please refresh and try again.')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [])

  useEffect(() => {
    loadReports()
  }, [loadReports])

  const evaluableRecords = useMemo(() => accuracy.filter(
    record => record.accuracy_evaluable && record.absolute_error !== null
  ), [accuracy])

  const averageError = evaluableRecords.length
    ? evaluableRecords.reduce((sum, record) => sum + Number(record.absolute_error || 0), 0) / evaluableRecords.length
    : null

  const totalLeftovers = accuracy.reduce((sum, record) => sum + (record.leftover ?? 0), 0)
  const hasKnownLeftovers = accuracy.some(record => record.leftover !== null && record.leftover !== undefined)

  const dailyChart = useMemo(() => {
    const grouped = new Map()
    for (const row of trends) {
      const current = grouped.get(row.date) || { date: row.date, sold: 0 }
      current.sold += Number(row.total_sold || 0)
      grouped.set(row.date, current)
    }
    return [...grouped.values()].sort((a, b) => a.date.localeCompare(b.date))
  }, [trends])

  const exportCsv = () => {
    const sections = [
      ['PREDICTION ACCURACY', accuracy],
      ['DEMAND HISTORY', trends],
    ]
    const lines = []
    for (const [title, rows] of sections) {
      lines.push(title)
      if (!rows.length) {
        lines.push('No records')
        continue
      }
      const headers = Object.keys(rows[0])
      lines.push(headers.map(value => JSON.stringify(value)).join(','))
      for (const row of rows) {
        lines.push(headers.map(key => JSON.stringify(row[key] ?? '')).join(','))
      }
      lines.push('')
    }
    const blob = new Blob([lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'smart-food-preparation-report.csv'
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  if (loading) {
    return <div className="flex justify-center py-20"><Loader2 className="h-8 w-8 animate-spin text-primary-500" /></div>
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Reports & Analytics</h1>
          <p className="text-sm text-gray-500">Review service activity, prediction accuracy and actual demand.</p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => loadReports(true)} disabled={refreshing} className="btn-secondary flex items-center gap-2">
            <RefreshCw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} /> Refresh
          </button>
          <button onClick={exportCsv} className="btn-secondary flex items-center gap-2" disabled={!accuracy.length && !trends.length}>
            <Download className="h-4 w-4" /> Export CSV
          </button>
        </div>
      </div>

      {error && <div className="card flex items-start gap-2 border border-red-200 bg-red-50 text-red-700" role="alert"><AlertCircle className="mt-0.5 h-5 w-5" /><p>{error}</p></div>}

      <div className="grid gap-4 md:grid-cols-3">
        <Metric label="Total service records" value={summary?.total_records?.toLocaleString() ?? '—'} detail={summary?.date_range_start ? `${summary.date_range_start} to ${summary.date_range_end}` : 'No recorded service history'} />
        <Metric label="Evaluated prediction records" value={evaluableRecords.length} detail="Verified, prediction-linked, non-sold-out sales" />
        <Metric label="Average absolute prediction error" value={averageError !== null ? averageError.toFixed(2) : '—'} detail="Lower values indicate closer predictions" />
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <Metric label="Active menu foods" value={summary?.total_active_items ?? '—'} />
        <Metric label="Known leftovers" value={hasKnownLeftovers ? totalLeftovers.toFixed(1) : '—'} detail="Only available when prepared quantity was recorded" />
        <Metric label="Model version" value={summary?.model_version ?? 'Not available'} detail={summary?.model_mae != null ? `Validation MAE: ${Number(summary.model_mae).toFixed(2)}` : 'Model evaluation metric unavailable'} />
      </div>

      <div className="card">
        <h2 className="mb-2 flex items-center gap-2 font-semibold"><BarChart3 className="h-5 w-5" /> Daily actual demand (last 30 days)</h2>
        {dailyChart.length ? (
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={dailyChart} margin={{ top: 8, right: 12, left: 0, bottom: 8 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} />
              <YAxis />
              <Tooltip />
              <Legend />
              <Bar dataKey="sold" fill="#2563eb" name="Actual sold" />
            </BarChart>
          </ResponsiveContainer>
        ) : <p className="text-sm text-gray-500">No actual sales history is available for this period.</p>}
      </div>

      <div className="card">
        <h2 className="mb-2 font-semibold">Prediction vs Actual Sales</h2>
        <p className="mb-4 text-sm text-gray-500">Sold-out records are shown in the service history but excluded from ordinary accuracy calculations because recorded sales may be lower than true demand.</p>
        {evaluableRecords.length ? (
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={evaluableRecords.slice(-30)}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="item_name" hide />
              <YAxis />
              <Tooltip />
              <Legend />
              <Bar dataKey="predicted" fill="#fb923c" name="Predicted demand" />
              <Bar dataKey="actual" fill="#2563eb" name="Actual sold" />
            </BarChart>
          </ResponsiveContainer>
        ) : <p className="text-sm text-gray-500">No complete prediction-linked sales records are available for accuracy evaluation yet.</p>}
      </div>

      <div className="card">
        <h2 className="mb-2 font-semibold">Demand history</h2>
        {trends.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="border-b text-left text-gray-500"><th className="py-3">Date</th><th>Food</th><th>Category</th><th>Sold</th><th>Prepared</th><th>Leftover</th></tr></thead>
              <tbody>{trends.map((record, index) => (
                <tr key={`${record.date}-${record.item_id}-${index}`} className="border-b last:border-0">
                  <td className="py-3">{record.date}</td><td>{record.item_name}</td><td>{record.category}</td>
                  <td>{record.total_sold}</td><td>{record.total_prepared ?? 'Not recorded'}</td><td>{record.leftover ?? 'Unknown'}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        ) : <p className="text-sm text-gray-500">No service history available yet.</p>}
      </div>
    </div>
  )
}
