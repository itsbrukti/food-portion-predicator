
import { useCallback, useEffect, useState } from 'react'
import {
  BrainCircuit,
  Loader2,
  RefreshCw,
  Database,
  TrendingUp,
  Clock,
  CheckCircle2,
  AlertCircle,
  Activity,
} from 'lucide-react'
import api from '../services/api'

function Metric({ label, value }) {
  return (
    <div className="rounded-lg border border-gray-200 p-4">
      <p className="text-xs text-gray-500">{label}</p>
      <p className="mt-2 text-xl font-semibold text-gray-900">{value ?? '—'}</p>
    </div>
  )
}

function formatDate(value) {
  if (!value) return 'Not available'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

function getTrainingStatus(status) {
  switch (status) {
    case 'running':
      return 'Running'
    case 'completed':
      return 'Completed'
    case 'deployed':
      return 'New model deployed'
    case 'rejected':
      return 'Candidate rejected; current model kept'
    case 'waiting_for_new_records':
      return 'Waiting for more records'
    case 'ready_to_train':
      return 'Ready for training'
    case 'failed':
      return 'Failed'
    case 'timeout':
      return 'Timed out'
    default:
      return 'Waiting for data'
  }
}

export default function ModelPage() {
  const [status, setStatus] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [refreshing, setRefreshing] = useState(false)

  const fetchStatus = useCallback(async (isRefresh = false, silent = false) => {
    if (isRefresh) setRefreshing(true)
    else if (!silent) setLoading(true)

    setError('')

    try {
      const { data } = await api.get('/model/status')
      setStatus(data)
    } catch (err) {
      setError(
        err.response?.data?.detail ||
        'Unable to load model status. Please try again.'
      )
    } finally {
      if (!silent) setLoading(false)
      setRefreshing(false)
    }
  }, [])

  useEffect(() => {
    fetchStatus()
    // Keep eligible-record counts and background-training status current.
    const interval = window.setInterval(() => fetchStatus(false, true), 15000)
    return () => window.clearInterval(interval)
  }, [fetchStatus])

  if (loading) {
    return (
      <div className="flex justify-center py-20">
        <Loader2 className="h-8 w-8 animate-spin text-primary-500" />
      </div>
    )
  }

  const progress = status?.training_progress
  const retraining = status?.automatic_retraining

  return (
    <div className="space-y-6">

      {/* Page heading */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Machine Learning Model</h1>
          <p className="text-sm text-gray-500">
            Model performance, training progress and automatic retraining.
          </p>
        </div>

        <button
          onClick={() => fetchStatus(true)}
          disabled={refreshing}
          className="btn-secondary flex items-center gap-2"
        >
          <RefreshCw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {/* Error message */}
      {error && (
        <div className="card border border-red-200 bg-red-50 text-red-700">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-5 w-5" />
            <p className="text-sm">{error}</p>
          </div>
          <button
            onClick={() => fetchStatus(true)}
            className="mt-3 text-sm font-semibold underline"
          >
            Try again
          </button>
        </div>
      )}

      {status && (
        <>
          {/* Information notice */}
          <div className="card border border-yellow-200 bg-yellow-50 text-sm text-yellow-900">
            Every successfully saved, verified actual-sales record is added to the
            operational training dataset and triggers automatic retraining. The
            model learns from actual sold quantities, never from its own predicted
            or recommended quantities. The processed Kaggle dataset remains part
            of the training data.
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <Metric label="Actual sales records stored" value={status.sales_record_summary?.total_sales_records ?? 0} />
            <Metric label="Actual sales rows included in training" value={status.sales_record_summary?.actual_sales_training_records ?? 0} />
            <Metric label="Predicted quantities used as training targets" value="No" />
          </div>

          {/* Training progress */}
          <div className="card space-y-4">
            <div className="flex items-center gap-2">
              <TrendingUp className="h-5 w-5 text-primary-600" />
              <h2 className="font-semibold">Actual-Sales Training Data</h2>
            </div>

            <div className="flex flex-wrap justify-between gap-2">
              <div>
                <p className="text-sm text-gray-500">Saved actual-sales records available</p>
                <p className="text-2xl font-bold">
                  {progress?.actual_sales_records ?? status.sales_record_summary?.actual_sales_training_records ?? 0}
                </p>
              </div>

              <div className="text-right">
                <p className="text-sm text-gray-500">Minimum-record threshold</p>
                <p className="text-2xl font-bold">None</p>
              </div>
            </div>

            <p className="text-sm text-gray-500">
              Every newly saved actual-sales row is included in the next full model training run.
            </p>

            <p className="text-sm font-medium text-green-700">
              No 20-record or additional-record threshold. A successful actual-sales save starts training automatically.
            </p>
          </div>

          {/* Automatic retraining */}
          <div className="card space-y-4">
            <div className="flex items-center gap-2">
              <Activity className="h-5 w-5 text-primary-600" />
              <h2 className="font-semibold">Automatic Retraining</h2>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-xs text-gray-500">Current training status</p>
                <p className="mt-1 text-lg font-semibold">
                  {getTrainingStatus(retraining?.status)}
                </p>
              </div>

              <span className={`rounded-full px-3 py-1 text-xs font-medium ${
                (retraining?.status === 'completed' || retraining?.status === 'deployed')
                  ? 'bg-green-100 text-green-700'
                  : retraining?.status === 'failed' || retraining?.status === 'timeout'
                  ? 'bg-red-100 text-red-700'
                  : retraining?.status === 'running'
                  ? 'bg-blue-100 text-blue-700'
                  : retraining?.status === 'rejected'
                  ? 'bg-orange-100 text-orange-700'
                  : 'bg-yellow-100 text-yellow-800'
              }`}>
                {getTrainingStatus(retraining?.status)}
              </span>
            </div>

            {retraining?.message && (
              <p className="rounded-lg bg-gray-50 p-3 text-sm text-gray-700">{retraining.message}</p>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              <Metric
                label="Actual sales rows in latest training"
                value={retraining?.actual_sales_records ?? status.sales_record_summary?.actual_sales_training_records ?? 0}
              />
              <Metric
                label="Training trigger"
                value="Every saved actual sale"
              />
              <Metric
                label="Last started"
                value={formatDate(retraining?.started_at)}
              />
              <Metric
                label="Last finished"
                value={formatDate(retraining?.finished_at)}
              />
            </div>

            {(retraining?.status === 'completed' || retraining?.status === 'deployed') && (
              <div className="flex items-center gap-2 text-sm text-green-700">
                <CheckCircle2 className="h-5 w-5" />
                Retraining process completed. Check the deployed model metrics below.
              </div>
            )}

            {(retraining?.status === 'failed' || retraining?.status === 'timeout') && (
              <div className="rounded-lg bg-red-50 p-3 text-sm text-red-700">
                <p className="font-semibold">Retraining did not complete successfully.</p>
                {retraining?.stderr && (
                  <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap text-xs">
                    {retraining.stderr}
                  </pre>
                )}
              </div>
            )}
          </div>

          {/* Deployed model */}
          <div className="card space-y-4">
            <div className="flex items-center gap-2">
              <BrainCircuit className="h-5 w-5 text-primary-600" />
              <h2 className="font-semibold">Deployed Model</h2>
            </div>

            {status.status === 'not_trained' ? (
              <div className="py-8 text-center">
                <BrainCircuit className="mx-auto h-12 w-12 text-gray-300" />
                <h3 className="mt-3 font-semibold">No trained model deployed</h3>
                <p className="mt-1 text-sm text-gray-500">
                  No model version was found in the deployment pointer.
                </p>
              </div>
            ) : (
              <>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  <Metric label="Model version" value={status.version} />
                  <Metric label="Algorithm" value={status.algorithm} />
                  <Metric label="Training dataset rows" value={status.dataset_rows?.toLocaleString()} />
                  <Metric label="Validation MAE" value={status.validation_mae?.toFixed(2)} />
                  <Metric label="Validation RMSE" value={status.validation_rmse?.toFixed(2)} />
                  <Metric label="Test MAE" value={status.test_mae?.toFixed(2)} />
                  <Metric label="Test RMSE" value={status.test_rmse?.toFixed(2)} />
                  <Metric label="Baseline test MAE" value={status.baseline_test_mae?.toFixed(2)} />
                  <Metric label="Actual sales used in training" value={status.actual_sales_rows ?? 0} />
                </div>

                <div className="flex items-center gap-2 border-t border-gray-100 pt-4 text-sm text-gray-600">
                  <Database className="h-4 w-4" />
                  Model training date: {formatDate(status.trained_at)}
                </div>

                {status.artifact_exists ? (
                  <div className="flex items-center gap-2 text-sm text-green-700">
                    <CheckCircle2 className="h-4 w-4" />
                    A model artifact is available for application predictions.
                  </div>
                ) : (
                  <div className="rounded-lg bg-red-50 p-3 text-sm text-red-700">The deployment pointer exists, but its model artifact is missing. Predictions must not be treated as verified until the artifact is restored.</div>
                )}
              </>
            )}
          </div>

          {status.per_item_test_error_analysis && Object.keys(status.per_item_test_error_analysis).length > 0 && (
            <div className="card space-y-3">
              <h2 className="font-semibold">Prediction Error by Food</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead><tr className="border-b text-gray-500"><th className="py-2 pr-3">Food</th><th className="pr-3">MAE</th><th className="pr-3">RMSE</th><th>Bias</th></tr></thead>
                  <tbody>{Object.entries(status.per_item_test_error_analysis).map(([food, metrics]) => (
                    <tr key={food} className="border-b last:border-0"><td className="py-2 pr-3">{food}</td><td className="pr-3">{Number(metrics.MAE).toFixed(2)}</td><td className="pr-3">{Number(metrics.RMSE).toFixed(2)}</td><td>{Number(metrics.Bias).toFixed(2)}</td></tr>
                  ))}</tbody>
                </table>
              </div>
              <p className="text-xs text-gray-500">Overall test bias: {status.overall_test_bias != null ? Number(status.overall_test_bias).toFixed(2) : 'Not available'}. Negative bias means under-prediction; positive bias means over-prediction.</p>
            </div>
          )}

          {status.robustness_analysis && Object.keys(status.robustness_analysis).length > 0 && (
            <div className="card space-y-3">
              <h2 className="font-semibold">Robustness Analysis</h2>
              <div className="grid gap-3 md:grid-cols-3">
                {Object.entries(status.robustness_analysis).map(([dimension, groups]) => (
                  <div key={dimension} className="rounded-lg border border-gray-200 p-3">
                    <h3 className="mb-2 text-sm font-semibold capitalize">{dimension.replaceAll('_', ' ')}</h3>
                    {Object.entries(groups || {}).map(([group, metrics]) => (
                      <div key={group} className="flex justify-between gap-2 border-t py-2 text-xs"><span>{group}</span><span>MAE {Number(metrics.MAE).toFixed(2)} · n={metrics.rows}</span></div>
                    ))}
                  </div>
                ))}
              </div>
            </div>
          )}

          {status.kaggle_model && status.kaggle_model.status !== 'not_trained' && (
            <div className="card space-y-3">
              <h2 className="font-semibold">Original Kaggle Reference Model</h2>
              <p className="text-sm text-gray-500">The initial experiment trained from the processed public Kaggle dataset. It is shown separately from the operational model used for forecasts.</p>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                <Metric label="Algorithm" value={status.kaggle_model.algorithm} />
                <Metric label="Dataset rows" value={status.kaggle_model.dataset_rows?.toLocaleString()} />
                <Metric label="Validation MAE" value={status.kaggle_model.validation_metrics?.MAE?.toFixed(2)} />
                <Metric label="Test MAE" value={status.kaggle_model.test_metrics?.MAE?.toFixed(2)} />
                <Metric label="Artifact available" value={status.kaggle_model.artifact_exists ? 'Yes' : 'No'} />
              </div>
            </div>
          )}

          <div className="card space-y-3">
            <div className="flex items-center justify-between gap-3">
              <h2 className="font-semibold">Retraining History</h2>
              <span className="text-xs text-gray-500">Latest 15 attempts</span>
            </div>
            {status.training_history?.length ? (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead><tr className="border-b text-gray-500"><th className="py-2 pr-3">Date</th><th className="pr-3">Result</th><th className="pr-3">Actual sales rows</th><th className="pr-3">Training rows</th><th>Model version</th></tr></thead>
                  <tbody>{status.training_history.map((entry) => (
                    <tr key={entry.file} className="border-b last:border-0">
                      <td className="py-2 pr-3">{formatDate(entry.run_at)}</td>
                      <td className="pr-3 capitalize">{entry.status || 'Unknown'}</td>
                      <td className="pr-3">{entry.actual_sales_rows ?? '—'}</td>
                      <td className="pr-3">{entry.training_dataset_rows ?? '—'}</td>
                      <td>{entry.deployed_version ?? '—'}</td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            ) : (
              <p className="text-sm text-gray-500">No retraining attempts have been recorded yet.</p>
            )}
          </div>
        </>
      )}
    </div>
  )
}
