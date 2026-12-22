import { useEffect, useState } from 'react'
import { useLocation, useNavigate, useParams, Link } from 'react-router-dom'
import { AlertTriangle, Cloud, ArrowLeft, Loader2 } from 'lucide-react'
import api from '../services/api'

export default function PredictionResultsPage() {
  const { id } = useParams()
  const location = useLocation()
  const navigate = useNavigate()
  const [result, setResult] = useState(location.state?.result || null)
  const [loading, setLoading] = useState(!result)

  useEffect(() => {
    if (result) return
    api.get(`/predictions/${id}`).then(({ data }) => setResult(data)).finally(() => setLoading(false))
  }, [id, result])

  if (loading) return <div className="flex justify-center py-20"><Loader2 className="h-8 w-8 animate-spin text-primary-500" /></div>
  if (!result) return <div className="card">Prediction not found.</div>

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <button onClick={() => navigate(-1)} className="text-sm text-gray-500 flex items-center gap-1 mb-2"><ArrowLeft className="h-4 w-4" /> Back</button>
          <h1 className="text-2xl font-bold">Prediction Results</h1>
          <p className="text-sm text-gray-500">{result.prediction_date} · Safety margin {((result.safety_margin - 1) * 100).toFixed(0)}%</p>
        </div>
        <Link to={`/service-records?prediction_run_id=${result.prediction_run_id}`} className="btn-primary">Record Actual Sales</Link>
      </div>

      <div className={`card flex items-center gap-3 ${result.weather.available ? 'bg-blue-50' : 'bg-yellow-50'}`}>
        <Cloud className="h-5 w-5" />
        {result.weather.available
          ? <div><b>{result.weather.condition}</b> · {result.weather.temperature_c}°C · {result.weather.precipitation_mm} mm</div>
          : <div><b>Weather unavailable.</b> Forecast data was not added to this prediction.</div>}
      </div>

      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="border-b text-left text-gray-500">
            <th className="py-3">Item</th><th>Category</th><th>Unit</th><th>Predicted Demand</th><th>Recommended Preparation</th><th>Status</th>
          </tr></thead>
          <tbody>
            {result.items.map(item => (
              <tr key={item.item_id} className="border-b last:border-0">
                <td className="py-3 font-medium">{item.item_name}</td>
                <td>{item.category}</td><td>{item.unit}</td>
                <td>{item.predicted_demand}</td>
                <td className="font-bold text-primary-700">{item.recommended_qty}</td>
                <td>{item.warning
                  ? <span className="badge-yellow flex w-fit items-center gap-1" title={item.warning}><AlertTriangle className="h-3 w-3" />Review estimate</span>
                  : <span className="badge-green">Ready</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-sm text-gray-500">
        Review estimates marked above: they use the bundled demonstration model because this menu item has no verified sales history.
        Record actual sales after service to personalize future forecasts.
      </p>
    </div>
  )
}
