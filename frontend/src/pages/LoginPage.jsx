import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { ChefHat, Loader2 } from 'lucide-react'

export default function LoginPage() {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const { login } = useAuth()
  const navigate = useNavigate()

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      await login(username, password)
      navigate('/')
    } catch (err) {
      setError(err.response?.data?.detail || 'Login failed. Please check your credentials.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="login-page">
      <div className="login-frame">
        <section className="login-story" aria-label="About Smart Food Prep">
          <div className="login-brand">
            <div className="brand-mark" aria-hidden="true">
              <ChefHat className="h-6 w-6" />
            </div>
            <div>
              <p className="login-brand__name">Smart Food Prep</p>
              <p className="login-brand__caption">Restaurant planning</p>
            </div>
          </div>

          <div className="login-story__copy">
            <p>Prepare with a clearer picture.</p>
            <h1>Know what the kitchen needs before service.</h1>
            <p className="login-story__description">
              Bring menu, weather and past service records together to plan the next meal.
            </p>
          </div>

          <div className="login-illustration" aria-hidden="true">
            <div className="login-plate">
              <div className="login-plate__center" />
            </div>
          </div>

          <p className="login-story__foot">
            Estimates support your decisions; verified service records make them more useful.
          </p>
        </section>

        <section className="login-content">
          <div className="login-form-shell">
            <h2>Welcome back</h2>
            <p className="login-form-shell__intro">Sign in to open your kitchen planning board.</p>

            <form onSubmit={handleSubmit} className="login-form">
              <div>
                <label htmlFor="username">Username</label>
                <input
                  id="username"
                  name="username"
                  type="text"
                  value={username}
                  onChange={e => setUsername(e.target.value)}
                  className="input"
                  placeholder="Enter your username"
                  autoComplete="username"
                  required
                  autoFocus
                />
              </div>
              <div>
                <label htmlFor="password">Password</label>
                <input
                  id="password"
                  name="password"
                  type="password"
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  className="input"
                  placeholder="Enter your password"
                  autoComplete="current-password"
                  required
                />
              </div>

              {error && (
                <div role="alert" aria-live="polite" className="login-form__error">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={loading}
                className="btn-accent login-form__submit"
              >
                {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
                {loading ? 'Signing in…' : 'Sign in'}
              </button>
            </form>

          </div>
        </section>
      </div>
    </main>
  )
}
