
import { useEffect, useState } from 'react'
import { BarChart3, Loader2, Download } from 'lucide-react'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts'
import api from '../services/api'

export default function ReportsPage() {
  const [accuracy, setAccuracy] = useState([])
  const [trends, setTrends] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([
      api.get('/reports/prediction-accuracy?days=90'),
      api.get('/reports/demand-trends?days=30'),
    ])
      .then(([accuracyResponse, trendsResponse]) => {
        setAccuracy(accuracyResponse.data)
        setTrends(trendsResponse.data)
      })
      .catch(() => {
        setError('Could not load reports. Please refresh and try again.')
      })
      .finally(() => setLoading(false))
  }, [])

  // Sold-out observations are not complete demand measurements.
  const evaluableRecords = accuracy.filter(
    record =>
      record.accuracy_evaluable &&
      record.absolute_error !== null
  )

  const averageError = evaluableRecords.length
    ? evaluableRecords.reduce(
        (sum, record) => sum + record.absolute_error,
        0
      ) / evaluableRecords.length
    : null

  const totalLeftovers = accuracy.reduce(
    (sum, record) => sum + (record.leftover ?? 0),
    0
  )

  const exportCsv = () => {
    const rows = accuracy.length ? accuracy : trends

    if (!rows.length) return

    const header = Object.keys(rows[0])

    const csv = [
      header.join(','),
      ...rows.map(row =>
        header.map(key => JSON.stringify(row[key] ?? '')).join(',')
      ),
    ].join('\n')

    const url = URL.createObjectURL(
      new Blob([csv], { type: 'text/csv' })
    )

    const link = document.createElement('a')
    link.href = url
    link.download = 'smart-food-report.csv'
    link.click()

    URL.revokeObjectURL(url)
  }

  if (loading) {
    return (
      <div className="flex justify-center py-20">
        <Loader2 className="h-8 w-8 animate-spin text-primary-500" />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center gap-3">
        <div>
          <h1 className="text-2xl font-bold">Reports & Analytics</h1>
          <p className="text-sm text-gray-500">
            Prediction accuracy, actual sales and preparation leftovers.
          </p>
        </div>

        <button
          onClick={exportCsv}
          className="btn-secondary flex gap-2"
          disabled={!accuracy.length && !trends.length}
        >
          <Download className="h-4 w-4" />
          Export CSV
        </button>
      </div>

      {error && (
        <div className="card text-red-600" role="alert">
          {error}
        </div>
      )}

      <div className="grid md:grid-cols-3 gap-4">
        <div className="card">
          <p className="text-sm text-gray-500">
            Evaluated prediction records
          </p>
          <p className="text-3xl font-bold">
            {evaluableRecords.length}
          </p>
        </div>

        <div className="card">
          <p className="text-sm text-gray-500">
            Average absolute error
          </p>
          <p className="text-3xl font-bold">
            {averageError !== null
              ? averageError.toFixed(2)
              : '—'}
          </p>
        </div>

        <div className="card">
          <p className="text-sm text-gray-500">
            Known leftovers
          </p>
          <p className="text-3xl font-bold">
            {accuracy.some(record => record.leftover !== null)
              ? totalLeftovers.toFixed(1)
              : '—'}
          </p>
        </div>
      </div>

      <div className="card">
        <h2 className="font-semibold mb-2 flex gap-2">
          <BarChart3 className="h-5 w-5" />
          Prediction vs Actual Sales
        </h2>

        <p className="text-sm text-gray-500 mb-4">
          Sold-out records are excluded from ordinary accuracy evaluation
          because their actual demand may be higher than recorded sales.
        </p>

        {evaluableRecords.length > 0 ? (
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={evaluableRecords.slice(-20)}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="item_name" hide />
              <YAxis />
              <Tooltip />
              <Legend />
              <Bar
                dataKey="predicted"
                fill="#fb923c"
                name="Predicted demand"
              />
              <Bar
                dataKey="actual"
                fill="#2563eb"
                name="Actual sold"
              />
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <p className="text-sm text-gray-500">
            No complete prediction-linked sales records are available
            for accuracy evaluation yet.
          </p>
        )}
      </div>

      <div className="card">
        <h2 className="font-semibold mb-2">Demand history</h2>
        <p className="text-sm text-gray-500 mb-3">
          Actual sold quantities are available even when preparation
          quantities were not recorded.
        </p>

        {trends.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-gray-500">
                  <th className="py-3">Date</th>
                  <th>Food</th>
                  <th>Category</th>
                  <th>Sold</th>
                  <th>Prepared</th>
                  <th>Leftover</th>
                </tr>
              </thead>
              <tbody>
                {trends.map((record, index) => (
                  <tr
                    key={`${record.date}-${record.item_id}-${index}`}
                    className="border-b last:border-0"
                  >
                    <td className="py-3">{record.date}</td>
                    <td>{record.item_name}</td>
                    <td>{record.category}</td>
                    <td>{record.total_sold}</td>
                    <td>{record.total_prepared ?? 'Not recorded'}</td>
                    <td>{record.leftover ?? 'Unknown'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-sm text-gray-500">
            No service history available yet.
          </p>
        )}
      </div>
    </div>
  )
}
