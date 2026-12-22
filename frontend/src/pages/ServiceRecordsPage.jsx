
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  Save,
  Loader2,
  AlertCircle,
  RefreshCw,
  ClipboardList,
  CheckCircle2,
  Lock,
  History,
  Search,
} from 'lucide-react'
import api from '../services/api'

const getLocalDateString = () => {
  const now = new Date()
  const year = now.getFullYear()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function getApiErrorMessage(error, fallback) {
  const detail = error.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail.map(issue => {
      const location = Array.isArray(issue.loc) ? issue.loc.join('.') : ''
      return [location, issue.msg].filter(Boolean).join(': ')
    }).join(' | ')
  }
  return error.message || fallback
}

const CATEGORY_ORDER = [
  'Traditional',
  'Modern',
  'Breakfast',
  'Drinks',
]

export default function ServiceRecordsPage() {
  const [searchParams] = useSearchParams()
  const requestedRunId = searchParams.get('prediction_run_id')
  const [predictions, setPredictions] = useState([])
  const [historyRecords, setHistoryRecords] = useState([])
  const [historySearch, setHistorySearch] = useState('')
  const [selectedRunId, setSelectedRunId] = useState('')
  const [sales, setSales] = useState({})
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')
  const [isError, setIsError] = useState(false)
  const [trainingQueued, setTrainingQueued] = useState(false)

  const loadPredictions = async (preserveMessage = false) => {
    setLoading(true)
    if (!preserveMessage) {
      setMessage('')
      setTrainingQueued(false)
    }
    setIsError(false)

    try {
      const [{ data }, historyResponse] = await Promise.all([
        api.get('/predictions'),
        api.get('/service-records'),
      ])

      setPredictions(data)
      setHistoryRecords(Array.isArray(historyResponse.data) ? historyResponse.data : [])

      const today = getLocalDateString()
      const completedServices = data.filter(run => run.prediction_date <= today)

      setSelectedRunId(previous => {
        if (
          previous &&
          completedServices.some(
            run => String(run.prediction_run_id) === String(previous)
          )
        ) {
          return previous
        }

        if (
          requestedRunId &&
          completedServices.some(
            run => String(run.prediction_run_id) === String(requestedRunId)
          )
        ) {
          return String(requestedRunId)
        }

        // Actual sales can only be recorded once the service date has arrived.
        const pending = completedServices.find(run =>
          run.status === 'completed' &&
          run.items?.length > 0 &&
          run.items.some(item => !item.sales_recorded)
        )

        return pending
          ? String(pending.prediction_run_id)
          : ''
      })

      setSales({})
    } catch (err) {
      setIsError(true)
      setMessage(getApiErrorMessage(err, 'Could not load saved predictions.'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadPredictions()
  }, [])

  const selectedRun = useMemo(
    () =>
      predictions.find(
        run =>
          String(run.prediction_run_id) === String(selectedRunId)
      ),
    [predictions, selectedRunId]
  )

  // Separate foods that already have sales from those
  // that still need actual sales entered.
  const recordedItems = useMemo(
    () =>
      selectedRun?.items?.filter(item => item.sales_recorded) || [],
    [selectedRun]
  )

  const pendingItems = useMemo(
    () =>
      selectedRun?.items?.filter(item => !item.sales_recorded) || [],
    [selectedRun]
  )

  const groupedItems = useMemo(() => {
    if (!selectedRun?.items) return []

    const known = CATEGORY_ORDER.map(category => ({
      category,
      items: selectedRun.items.filter(
        item =>
          item.category?.toLowerCase() === category.toLowerCase()
      ),
    })).filter(group => group.items.length > 0)

    const knownSet = new Set(CATEGORY_ORDER.map(c => c.toLowerCase()))
    const extraMap = new Map()
    for (const item of selectedRun.items) {
      const cat = item.category || 'Other'
      if (!knownSet.has(cat.toLowerCase())) {
        if (!extraMap.has(cat)) extraMap.set(cat, [])
        extraMap.get(cat).push(item)
      }
    }
    const extra = [...extraMap.entries()].map(([category, items]) => ({ category, items }))
    return [...known, ...extra]
  }, [selectedRun])

  const filteredHistory = useMemo(() => {
    const q = historySearch.trim().toLowerCase()
    if (!q) return historyRecords.slice(0, 50)
    return historyRecords.filter(record =>
      (record.item_name || '').toLowerCase().includes(q) ||
      (record.service_date || '').toLowerCase().includes(q) ||
      String(record.prediction_run_id ?? '').includes(q)
    ).slice(0, 50)
  }, [historyRecords, historySearch])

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

    if (!selectedRun.items?.length) {
      setIsError(true)
      setMessage('The selected prediction has no food items.')
      return
    }

    if (pendingItems.length === 0) {
      setIsError(true)
      setMessage('All foods already have actual sales records.')
      return
    }

    // Save only foods for which the user entered an actual sold quantity.
    // This supports recording sales in multiple batches without forcing every
    // predicted food to be entered in one submission.
    const itemsToSave = pendingItems.filter(item => {
      const value = sales[item.item_id]?.sold_qty
      return value !== undefined && value !== ''
    })

    if (itemsToSave.length === 0) {
      setIsError(true)
      setMessage('Enter an actual sold quantity for at least one food before saving.')
      return
    }

    for (const item of itemsToSave) {
      const sold = Number(sales[item.item_id]?.sold_qty)

      if (!Number.isFinite(sold) || sold < 0) {
        setIsError(true)
        setMessage(
          `Enter a valid non-negative sold quantity for ${item.item_name}.`
        )
        return
      }
    }

    // Submit ONLY foods without existing sales records.
    const payload = {
      prediction_run_id: selectedRun.prediction_run_id,
      service_date: selectedRun.prediction_date,
      service_period: 'All-day',
      items: itemsToSave.map(item => ({
        item_id: item.item_id,
        sold_qty: Number(sales[item.item_id].sold_qty),
        sold_out_flag: !!sales[item.item_id]?.sold_out_flag,
        notes: sales[item.item_id]?.notes?.trim() || null,
      })),
    }

    setSaving(true)

    try {
      const { data } = await api.post('/service-records', payload)

      setTrainingQueued(Boolean(data.training_triggered))
      setMessage(
        `${data.saved_records} new actual sales saved. ${data.already_saved_records || 0} were already saved. ${data.linked_existing_records || 0} older records were linked to the prediction. Automatic model training ${data.training_triggered ? 'has been queued' : 'was not needed'}.`
      )

      setSales({})

      // Reload to display the newly saved foods as recorded.
      await loadPredictions(true)

      setIsError(false)
    } catch (err) {
      setIsError(true)
      setMessage(getApiErrorMessage(err, 'Failed to save actual sales. Please check the entries and try again.'))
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
        <h1 className="text-2xl font-bold">
          Record Actual Sales
        </h1>

        <p className="text-sm text-gray-500 mt-1">
          Select a saved prediction and enter how many portions or
          drinks were actually sold. Previously recorded foods are
          protected from being overwritten.
        </p>
      </header>

      {message && (
        <div
          className="card flex items-start gap-2"
          role="alert"
          aria-live="polite"
        >
          {isError ? (
            <AlertCircle className="h-5 w-5 text-red-500 flex-shrink-0" />
          ) : (
            <CheckCircle2 className="h-5 w-5 text-green-600 flex-shrink-0" />
          )}

          <div className="space-y-1">
            <span className={isError ? 'text-red-600' : 'text-green-600'}>
              {message}
            </span>
            {!isError && trainingQueued && (
              <div>
                <Link to="/model" className="text-sm font-medium text-primary-700 underline">
                  View live retraining status on the ML Model page
                </Link>
              </div>
            )}
          </div>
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
              Choose a prediction for a service date that has already arrived. Future predictions are disabled until their service date.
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
            No saved predictions found. Generate a prediction
            before recording sales.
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
            <option value="">
              Select a saved prediction
            </option>

            {predictions.map(run => {
              const recordedCount =
                run.items?.filter(item => item.sales_recorded).length || 0

              const totalCount = run.items?.length || 0
              const pendingCount = totalCount - recordedCount

              let status = run.prediction_date > getLocalDateString()
                ? 'Service date not reached'
                : 'Awaiting sales'

              if (run.prediction_date <= getLocalDateString() && recordedCount > 0 && pendingCount > 0) {
                status = `${recordedCount} recorded, ${pendingCount} remaining`
              } else if (run.prediction_date <= getLocalDateString() && totalCount > 0 && pendingCount === 0) {
                status = 'All sales recorded'
              }

              const categories = [...new Set(
                (run.items || []).map(item => item.category).filter(Boolean)
              )].join(', ')

              return (
                <option
                  key={run.prediction_run_id}
                  value={run.prediction_run_id}
                  disabled={run.prediction_date > getLocalDateString()}
                >
                  {run.prediction_date} · Run #{run.prediction_run_id}{categories ? ` (${categories})` : ''} — {status}
                </option>
              )
            })}
          </select>
        )}

        {selectedRun && (
          <div className="grid gap-3 sm:grid-cols-3 text-sm">
            <div className="rounded-lg bg-gray-50 p-3">
              <span className="text-gray-500">
                Prediction date
              </span>

              <p className="font-semibold">
                {selectedRun.prediction_date}
              </p>
            </div>

            <div className="rounded-lg bg-gray-50 p-3">
              <span className="text-gray-500">
                Recorded foods
              </span>

              <p className="font-semibold text-green-700">
                {recordedItems.length}
              </p>
            </div>

            <div className="rounded-lg bg-gray-50 p-3">
              <span className="text-gray-500">
                Remaining foods
              </span>

              <p className="font-semibold text-primary-700">
                {pendingItems.length}
              </p>
            </div>
          </div>
        )}
      </section>

      {selectedRun && recordedItems.length > 0 && (
        <section className="card space-y-3">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-5 w-5 text-green-600" />

            <h2 className="font-semibold">
              Already recorded foods
            </h2>
          </div>

          <p className="text-sm text-gray-500">
            These actual sales are already saved in the database.
            They cannot be edited or submitted again here.
          </p>

          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-gray-500">
                  <th className="py-3 pr-3">Food</th>
                  <th className="pr-3">Category</th>
                  <th className="pr-3">Predicted demand</th>
                  <th className="pr-3">Actual sold</th>
                  <th className="pr-3">Sold out?</th>
                  <th>Status</th>
                </tr>
              </thead>

              <tbody>
                {recordedItems.map(item => (
                  <tr
                    key={item.item_id}
                    className="border-b last:border-0"
                  >
                    <td className="py-3 pr-3 font-medium">
                      {item.item_name}
                    </td>

                    <td className="pr-3 text-gray-600">
                      {item.category || '—'}
                    </td>

                    <td className="pr-3 text-gray-600">
                      {item.predicted_demand}
                    </td>

                    <td className="pr-3 font-semibold">
                      {item.actual_sold_qty ?? 'Recorded'}
                    </td>

                    <td className="pr-3">
                      {item.sold_out_flag ? 'Yes' : 'No'}
                    </td>

                    <td>
                      <span className="inline-flex items-center gap-1 text-green-700">
                        <Lock className="h-3.5 w-3.5" />
                        Already Recorded
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {selectedRun && pendingItems.length > 0 && (
        <>
          <div className="card">
            <h2 className="font-semibold">
              Enter remaining actual sold quantities
            </h2>

            <p className="text-sm text-gray-500 mt-1">
              Enter zero if an item was not sold. Mark Sold Out
              when the food ran out during service. Preparation
              quantities are not required.
            </p>
          </div>

          {groupedItems.map(group => {
            const remainingGroupItems = group.items.filter(
              item => !item.sales_recorded
            )

            if (remainingGroupItems.length === 0) {
              return null
            }

            return (
              <section
                key={group.category}
                className="space-y-3"
              >
                <div className="flex items-center justify-between">
                  <h2 className="text-lg font-bold">
                    {group.category}
                  </h2>

                  <span className="text-sm text-gray-500">
                    {remainingGroupItems.length} remaining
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
                      {remainingGroupItems.map(item => (
                        <tr
                          key={item.item_id}
                          className="border-b last:border-0"
                        >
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
                              value={
                                sales[item.item_id]?.sold_qty ?? ''
                              }
                              onChange={event =>
                                updateSale(
                                  item.item_id,
                                  'sold_qty',
                                  event.target.value
                                )
                              }
                              disabled={saving}
                            />
                          </td>

                          <td className="pr-3">
                            <input
                              type="checkbox"
                              checked={
                                !!sales[item.item_id]?.sold_out_flag
                              }
                              onChange={event =>
                                updateSale(
                                  item.item_id,
                                  'sold_out_flag',
                                  event.target.checked
                                )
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
                              value={
                                sales[item.item_id]?.notes ?? ''
                              }
                              onChange={event =>
                                updateSale(
                                  item.item_id,
                                  'notes',
                                  event.target.value
                                )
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
            )
          })}

          <div className="flex justify-end">
            <button
              type="button"
              onClick={saveSales}
              disabled={saving || pendingItems.length === 0 || !pendingItems.some(item => sales[item.item_id]?.sold_qty !== undefined && sales[item.item_id]?.sold_qty !== '')}
              className="btn-primary flex items-center justify-center gap-2"
            >
              {saving ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Save className="h-4 w-4" />
              )}

              {saving
                ? 'Saving sales...'
                : `Save ${pendingItems.filter(item => sales[item.item_id]?.sold_qty !== undefined && sales[item.item_id]?.sold_qty !== '').length} entered actual sales`}
            </button>
          </div>
        </>
      )}

      {selectedRun && pendingItems.length === 0 && (
        <div className="card border border-green-200 bg-green-50 text-green-800">
          <div className="flex items-center gap-2 font-semibold">
            <CheckCircle2 className="h-5 w-5" />
            All actual sales have been recorded.
          </div>

          <p className="text-sm mt-1">
            All {recordedItems.length} predicted foods have saved
            actual sales records.
          </p>
        </div>
      )}

      <section className="card space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold flex items-center gap-2">
              <History className="h-5 w-5" />
              Saved Actual Sales History
            </h2>
            <p className="text-sm text-gray-500">
              Showing {filteredHistory.length} of {historyRecords.length} saved database records used for reporting and continuous learning.
            </p>
          </div>
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-gray-400" />
            <input
              type="text"
              className="input pl-8 w-64"
              placeholder="Filter by food, date, or run #"
              value={historySearch}
              onChange={event => setHistorySearch(event.target.value)}
            />
          </div>
        </div>

        {filteredHistory.length === 0 ? (
          <p className="text-sm text-gray-500">
            No matching saved actual sales records found.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-gray-500">
                  <th className="py-2 pr-3">Date</th>
                  <th className="pr-3">Run #</th>
                  <th className="pr-3">Food</th>
                  <th className="pr-3">Recommended</th>
                  <th className="pr-3">Actual sold</th>
                  <th className="pr-3">Prepared</th>
                  <th className="pr-3">Sold out?</th>
                  <th>Notes</th>
                </tr>
              </thead>
              <tbody>
                {filteredHistory.map(record => (
                  <tr key={record.id} className="border-b last:border-0">
                    <td className="py-2 pr-3 whitespace-nowrap">{record.service_date}</td>
                    <td className="pr-3 text-gray-600">{record.prediction_run_id ? `#${record.prediction_run_id}` : 'Unlinked'}</td>
                    <td className="pr-3 font-medium">{record.item_name}</td>
                    <td className="pr-3 text-gray-600">{record.predicted_qty ?? '—'}</td>
                    <td className="pr-3 font-semibold">{record.sold_qty}</td>
                    <td className="pr-3 text-gray-600">{record.prepared_qty ?? '—'}</td>
                    <td className="pr-3">{record.sold_out_flag ? 'Yes' : 'No'}</td>
                    <td className="text-gray-500">{record.notes || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
