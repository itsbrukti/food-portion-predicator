
import { useEffect, useMemo, useState } from 'react'
import {
  Save,
  Loader2,
  AlertCircle,
  RefreshCw,
  ClipboardList,
  CheckCircle2,
} from 'lucide-react'
import api from '../services/api'

const CATEGORY_ORDER = [
  'Traditional',
  'Modern',
  'Breakfast',
  'Drinks',
]

export default function ServiceRecordsPage() {
  const [predictions, setPredictions] = useState([])
  const [selectedRunId, setSelectedRunId] = useState('')
  const [sales, setSales] = useState({})
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')
  const [isError, setIsError] = useState(false)

  const loadPredictions = async () => {
    setLoading(true)
    setMessage('')
    setIsError(false)

    try {
      const { data } = await api.get('/predictions')

      setPredictions(data)

      // Keep the current selection if it still exists.
      setSelectedRunId(previous => {
        if (previous && data.some(
          run => String(run.prediction_run_id) === String(previous)
        )) {
          return previous
        }

        const pending = data.find(run =>
          run.status === 'completed' &&
          run.items?.length > 0 &&
          !run.items.some(item => item.sales_recorded)
        )

        return pending ? String(pending.prediction_run_id) : ''
      })

      setSales({})
    } catch (err) {
      setIsError(true)
      setMessage(
        err.response?.data?.detail ||
        'Could not load saved predictions.'
      )
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadPredictions()
  }, [])

  const selectedRun = useMemo(
    () => predictions.find(
      run => String(run.prediction_run_id) === String(selectedRunId)
    ),
    [predictions, selectedRunId]
  )

  const alreadyRecorded = selectedRun?.items?.some(
    item => item.sales_recorded
  ) || false

  const groupedItems = useMemo(() => {
    if (!selectedRun?.items) return []

    return CATEGORY_ORDER.map(category => ({
      category,
      items: selectedRun.items.filter(
        item => item.category?.toLowerCase() === category.toLowerCase()
      ),
    })).filter(group => group.items.length > 0)
  }, [selectedRun])

  const updateSale = (itemId, field, value) => {
    setSales(previous => ({
      ...previous,
      [itemId]: {
        ...previous[itemId],
        [field]: value,
      },
    }))
  }

  const saveSales = async () => {
    setMessage('')
    setIsError(false)

    if (!selectedRun) {
      setIsError(true)
      setMessage('Select a saved prediction first.')
      return
    }

    if (alreadyRecorded) {
      setIsError(true)
      setMessage(
        'Sales have already been recorded for at least one item in this prediction. Choose another prediction.'
      )
      return
    }

    if (!selectedRun.items?.length) {
      setIsError(true)
      setMessage('The selected prediction has no food items.')
      return
    }

    // Every predicted item must have an actual sold quantity.
    const missing = selectedRun.items.filter(item => {
      const value = sales[item.item_id]?.sold_qty
      return value === undefined || value === ''
    })

    if (missing.length > 0) {
      setIsError(true)
      setMessage(
        `Enter actual sold quantities for every food. Missing: ${missing.map(item => item.item_name).join(', ')}`
      )
      return
    }

    for (const item of selectedRun.items) {
      const record = sales[item.item_id]
      const sold = Number(record.sold_qty)

      if (!Number.isFinite(sold) || sold < 0) {
        setIsError(true)
        setMessage(`Enter a valid non-negative sold quantity for ${item.item_name}.`)
        return
      }
    }

    const payload = {
      prediction_run_id: selectedRun.prediction_run_id,
      service_date: selectedRun.prediction_date,
      service_period: 'All-day',
      items: selectedRun.items.map(item => ({
        item_id: item.item_id,
        sold_qty: Number(sales[item.item_id].sold_qty),
        sold_out_flag: !!sales[item.item_id]?.sold_out_flag,
        notes: sales[item.item_id]?.notes?.trim() || null,
      })),
    }

    setSaving(true)

    try {
      const { data } = await api.post('/service-records', payload)

      setMessage(
        `${data.saved_records} actual sales records saved and linked to prediction #${data.prediction_run_id}.`
      )

      setSales({})
      await loadPredictions()
      setIsError(false)
    } catch (err) {
      const detail = err.response?.data?.detail

      setIsError(true)
      setMessage(
        typeof detail === 'string'
          ? detail
          : 'Failed to save actual sales. Please check the entries and try again.'
      )
    } finally {
      setSaving(false)
    }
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
      <header>
        <h1 className="text-2xl font-bold">Record Actual Sales</h1>
        <p className="text-sm text-gray-500 mt-1">
          Select a saved prediction and enter how many portions or drinks were actually sold.
        </p>
      </header>

      {message && (
        <div
          className="card flex items-start gap-2"
          role="alert"
          aria-live="polite"
        >
          {isError
            ? <AlertCircle className="h-5 w-5 text-red-500 flex-shrink-0" />
            : <CheckCircle2 className="h-5 w-5 text-green-600 flex-shrink-0" />}
          <span className={isError ? 'text-red-600' : 'text-green-600'}>
            {message}
          </span>
        </div>
      )}

      <section className="card space-y-4">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold flex items-center gap-2">
              <ClipboardList className="h-5 w-5" />
              Saved predictions
            </h2>
            <p className="text-sm text-gray-500">
              Choose the prediction used for this service.
            </p>
          </div>

          <button
            type="button"
            onClick={loadPredictions}
            disabled={saving}
            className="btn-secondary flex items-center gap-2"
          >
            <RefreshCw className="h-4 w-4" />
            Refresh
          </button>
        </div>

        {predictions.length === 0 ? (
          <p className="text-sm text-gray-500">
            No saved predictions found. Generate a prediction before recording sales.
          </p>
        ) : (
          <select
            className="input w-full"
            value={selectedRunId}
            onChange={event => {
              setSelectedRunId(event.target.value)
              setSales({})
              setMessage('')
              setIsError(false)
            }}
            disabled={saving}
          >
            <option value="">Select a saved prediction</option>
            {predictions.map(run => {
  const hasSales = run.items?.some(item => item.sales_recorded)

  const foodNames = run.items?.length
    ? run.items.map(item => item.item_name).join(', ')
    : 'No food items'

  return (
    <option
      key={run.prediction_run_id}
      value={run.prediction_run_id}
    >
      {run.prediction_date} — {foodNames}
      {hasSales ? ' — Sales already recorded' : ' — Awaiting sales'}
    </option>
  )
})}
          </select>
        )}

        {selectedRun && (
          <div className="grid gap-3 sm:grid-cols-3 text-sm">
            <div className="rounded-lg bg-gray-50 p-3">
              <span className="text-gray-500">Prediction date</span>
              <p className="font-semibold">{selectedRun.prediction_date}</p>
            </div>
            <div className="rounded-lg bg-gray-50 p-3 sm:col-span-2">
  <span className="text-gray-500">Predicted foods</span>
  <p className="font-semibold">
    {selectedRun.items?.map(item => item.item_name).join(', ') || 'No food items'}
  </p>
</div>
            <div className="rounded-lg bg-gray-50 p-3">
              <span className="text-gray-500">Food items</span>
              <p className="font-semibold">{selectedRun.item_count}</p>
            </div>
          </div>
        )}
      </section>

      {selectedRun && alreadyRecorded && (
        <div className="card border border-yellow-300 bg-yellow-50 text-yellow-800">
          Sales already exist for one or more items in this prediction.
          Historical records cannot be overwritten. Select another prediction.
        </div>
      )}

      {selectedRun && !alreadyRecorded && (
        <>
          <div className="card">
            <h2 className="font-semibold">Enter actual sold quantities</h2>
            <p className="text-sm text-gray-500 mt-1">
              Enter zero if an item was not sold. Mark Sold Out when the food ran out during service.
              Preparation quantities are not required.
            </p>
          </div>

          {groupedItems.map(group => (
            <section key={group.category} className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-bold">{group.category}</h2>
                <span className="text-sm text-gray-500">
                  {group.items.length} items
                </span>
              </div>

              <div className="card overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b text-left text-gray-500">
                      <th className="py-3 pr-3">Food</th>
                      <th className="pr-3">Predicted demand</th>
                      <th className="pr-3">Recommended quantity</th>
                      <th className="pr-3">Actual sold</th>
                      <th className="pr-3">Sold out?</th>
                      <th>Notes</th>
                    </tr>
                  </thead>

                  <tbody>
                    {group.items.map(item => (
                      <tr key={item.item_id} className="border-b last:border-0">
                        <td className="py-3 pr-3 font-medium">
                          {item.item_name}
                          <div className="text-xs text-gray-400">
                            {item.unit}
                          </div>
                        </td>

                        <td className="pr-3">
                          {item.predicted_demand}
                        </td>

                        <td className="pr-3 font-semibold text-primary-700">
                          {item.recommended_qty}
                        </td>

                        <td className="pr-3">
                          <input
                            type="number"
                            min="0"
                            step="0.01"
                            className="input w-24"
                            placeholder="Required"
                            value={sales[item.item_id]?.sold_qty ?? ''}
                            onChange={event =>
                              updateSale(item.item_id, 'sold_qty', event.target.value)
                            }
                            disabled={saving}
                          />
                        </td>

                        <td className="pr-3">
                          <input
                            type="checkbox"
                            checked={!!sales[item.item_id]?.sold_out_flag}
                            onChange={event =>
                              updateSale(item.item_id, 'sold_out_flag', event.target.checked)
                            }
                            disabled={saving}
                            aria-label={`Mark ${item.item_name} as sold out`}
                          />
                        </td>

                        <td>
                          <input
                            type="text"
                            className="input min-w-36"
                            placeholder="Optional"
                            value={sales[item.item_id]?.notes ?? ''}
                            onChange={event =>
                              updateSale(item.item_id, 'notes', event.target.value)
                            }
                            disabled={saving}
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          ))}

          <div className="flex justify-end">
            <button
              type="button"
              onClick={saveSales}
              disabled={saving || !selectedRun.items?.length}
              className="btn-primary flex items-center justify-center gap-2"
            >
              {saving
                ? <Loader2 className="h-4 w-4 animate-spin" />
                : <Save className="h-4 w-4" />}
              {saving ? 'Saving sales...' : 'Save actual sales'}
            </button>
          </div>
        </>
      )}
    </div>
  )
}
