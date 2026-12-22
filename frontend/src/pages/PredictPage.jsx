import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import api from '../services/api'
import { CalendarCheck, Cloud, Star, Loader2, AlertCircle } from 'lucide-react'

const PREDICTION_REQUEST_TIMEOUT_MS = 60_000

export default function PredictPage() {
  const [date, setDate] = useState('')
  const [isHoliday, setIsHoliday] = useState(false)
  const [holidayName, setHolidayName] = useState('')
  const [specialEvent, setSpecialEvent] = useState('')
  const [categoryFilter, setCategoryFilter] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const navigate = useNavigate()

  const now = new Date()
  const today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const payload = {
        prediction_date: date,
        is_holiday: isHoliday,
        holiday_name: holidayName || null,
        special_event: specialEvent || null,
        category_filter: categoryFilter,
      }
      const { data } = await api.post('/predictions', payload, {
        timeout: PREDICTION_REQUEST_TIMEOUT_MS,
      })
      navigate(`/predict/results/${data.prediction_run_id}`, { state: { result: data } })
    } catch (err) {
      if (err.response?.data?.detail) {
        setError(err.response.data.detail)
      } else if (err.code === 'ECONNABORTED' || err.code === 'ETIMEDOUT') {
        setError('The prediction request timed out. Check your internet connection and try again.')
      } else if (!err.response) {
        setError('Could not reach the prediction service. Check your internet connection and try again.')
      } else {
        setError('Failed to generate prediction. Please try again.')
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="predict-page">
      <header className="predict-heading">
        <p className="predict-heading__kicker">Forecast</p>
        <h1>Get ready for your next service.</h1>
        <p>
          Choose a date and add any useful context. The forecast covers all active menu items
          unless you narrow it to one category.
        </p>
      </header>

      <form onSubmit={handleSubmit} className="card predict-form">
        <div className="predict-form__fields">
          <div className="predict-field">
            <label htmlFor="prediction-date">
              <CalendarCheck className="h-4 w-4" aria-hidden="true" />
              Service date <span className="required-mark">(required)</span>
            </label>
            <input
              id="prediction-date"
              type="date"
              value={date}
              onChange={e => setDate(e.target.value)}
              min={today}
              className="input"
              required
            />
            <p>Select today or a future date.</p>
          </div>

          <div className="predict-weather">
            <div className="predict-weather__icon" aria-hidden="true">
              <Cloud className="h-5 w-5" />
            </div>
            <div>
              <h2>Weather is included automatically</h2>
              <p>
                The forecast uses the restaurant's saved location. An internet connection is
                needed to retrieve weather conditions.
              </p>
            </div>
          </div>

          <div className="predict-holiday">
            <label htmlFor="is-holiday" className="predict-holiday__toggle">
              <input
                id="is-holiday"
                type="checkbox"
                checked={isHoliday}
                onChange={e => setIsHoliday(e.target.checked)}
              />
              <span>
                <strong>It's a public holiday</strong>
                <small>Holiday dates can change demand.</small>
              </span>
            </label>
            {isHoliday && (
              <div className="predict-field predict-holiday__name">
                <label htmlFor="holiday-name">Holiday name <span>(optional)</span></label>
                <input
                  id="holiday-name"
                  type="text"
                  value={holidayName}
                  onChange={e => setHolidayName(e.target.value)}
                  placeholder="For example, Enkutatash"
                  className="input"
                />
              </div>
            )}
          </div>

          <div className="predict-field">
            <label htmlFor="special-event">
              <Star className="h-4 w-4" aria-hidden="true" />
              Special event <span>(optional)</span>
            </label>
            <input
              id="special-event"
              type="text"
              value={specialEvent}
              onChange={e => setSpecialEvent(e.target.value)}
              placeholder="For example, a graduation or corporate dinner"
              className="input"
            />
          </div>

          <div className="predict-field">
            <label htmlFor="category-filter">Menu category <span className="required-mark">(required)</span></label>
            <select
              id="category-filter"
              value={categoryFilter}
              onChange={e => setCategoryFilter(e.target.value)}
              className="input"
              required
            >
              <option value="" disabled>Select a category</option>
              <option value="Traditional">Traditional</option>
              <option value="Modern">Modern</option>
              <option value="Breakfast">Breakfast</option>
              <option value="Drinks">Drinks</option>
            </select>
            <p>The forecast will include active foods from the selected category.</p>
          </div>
        </div>

        {error && (
          <div className="predict-error" role="alert" aria-live="polite">
            <AlertCircle className="mt-0.5 h-4 w-4 flex-shrink-0" aria-hidden="true" />
            <p className="m-0">{error}</p>
          </div>
        )}

        <div className="predict-form__footer">
          <p>Use forecasts as a planning guide and compare them with actual service records.</p>
          <button
            type="submit"
            disabled={loading || !date || !categoryFilter}
            className="btn-accent predict-submit"
          >
            {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
            {loading ? 'Generating forecast…' : 'Generate forecast'}
          </button>
        </div>
      </form>
    </div>
  )
}
