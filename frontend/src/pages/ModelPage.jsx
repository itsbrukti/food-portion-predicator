import { useEffect, useState } from 'react'
import { BrainCircuit, Loader2, RefreshCw } from 'lucide-react'
import api from '../services/api'

export default function ModelPage() {
  const [status, setStatus] = useState(null)
  const [loading, setLoading] = useState(true)
  useEffect(() => { api.get('/model/status').then(({data})=>setStatus(data)).finally(()=>setLoading(false)) }, [])
  if (loading) return <div className="flex justify-center py-20"><Loader2 className="h-8 w-8 animate-spin text-primary-500" /></div>
  return <div className="space-y-6"><div><h1 className="text-2xl font-bold">Machine Learning Model</h1><p className="text-sm text-gray-500">Deployed model version and evaluation metrics</p></div>
    <div className="card border-yellow-200 bg-yellow-50 text-sm text-yellow-900">
  The operational menu currently contains nine active Kaggle-based food items.
  Model performance must be evaluated using verified, complete sales observations.
  Sold-out observations are retained but are not treated as complete demand
  measurements. Review forecasts carefully, especially for items without
  sufficient historical sales.
</div>
    <div className="card">
      {status?.status === 'not_trained' ? <div className="text-center py-10"><BrainCircuit className="h-12 w-12 mx-auto text-gray-300"/><h2 className="mt-3 font-semibold">No trained model deployed</h2><p className="text-sm text-gray-500">Run the training pipeline to create the first model artifact.</p></div> :
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div><p className="text-xs text-gray-500">Version</p><p className="font-semibold">{status?.version||'—'}</p></div>
        <div><p className="text-xs text-gray-500">Algorithm</p><p className="font-semibold">{status?.algorithm||'—'}</p></div>
        <div><p className="text-xs text-gray-500">Validation MAE</p><p className="font-semibold">{status?.validation_mae?.toFixed(2)||'—'}</p></div>
        <div><p className="text-xs text-gray-500">Test MAE</p><p className="font-semibold">{status?.test_mae?.toFixed(2)||'—'}</p></div>
        <div><p className="text-xs text-gray-500">Training rows</p><p className="font-semibold">{status?.dataset_rows?.toLocaleString()||'—'}</p></div>
        <div><p className="text-xs text-gray-500">Validation RMSE</p><p className="font-semibold">{status?.validation_rmse?.toFixed(2)||'—'}</p></div>
        <div><p className="text-xs text-gray-500">Status</p><span className="badge-green">{status?.status}</span></div>
      </div>}
    </div>
  </div>
}
