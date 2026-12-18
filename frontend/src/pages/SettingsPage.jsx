import { useEffect, useState } from 'react'
import { Save, MapPin, Loader2, KeyRound, UserRound } from 'lucide-react'
import api from '../services/api'
import { useAuth } from '../contexts/AuthContext'

export default function SettingsPage() {
  const { user, refreshUser } = useAuth()
  const [form, setForm] = useState({ name:'', address:'', latitude:'', longitude:'', timezone:'Africa/Addis_Ababa', safety_margin:1.05 })
  const [account, setAccount] = useState({ username: user?.username || '', current_password:'', new_password:'' })
  const [loading, setLoading] = useState(true)
  const [message, setMessage] = useState('')
  const [accountMessage, setAccountMessage] = useState('')
  useEffect(() => { api.get('/restaurant').then(({data}) => setForm({...data, safety_margin:data.safety_margin || 1.05})).catch(err => setMessage(err.response?.data?.detail || 'Could not load restaurant settings.')).finally(() => setLoading(false)) }, [])
  const update = (k,v) => setForm(f => ({...f,[k]:v}))
  const save = async (e) => {
    e.preventDefault(); setMessage('')
    try { const payload = {...form, latitude:Number(form.latitude), longitude:Number(form.longitude), safety_margin:Number(form.safety_margin)}; await api.put('/restaurant', payload); setMessage('Restaurant settings saved.') }
    catch (err) { setMessage(err.response?.data?.detail || 'Failed to save settings.') }
  }
  const saveAccount = async (e) => {
    e.preventDefault(); setAccountMessage('')
    try {
      const { data } = await api.put('/auth/account', { username:account.username, current_password:account.current_password, new_password:account.new_password || null })
      localStorage.setItem('token', data.access_token)
      const nextUser = { ...user, username:account.username }
      localStorage.setItem('user', JSON.stringify(nextUser))
      if (refreshUser) refreshUser(nextUser)
      setAccount({ username:account.username, current_password:'', new_password:'' })
      setAccountMessage('Admin account updated successfully.')
    } catch (err) { setAccountMessage(err.response?.data?.detail || 'Failed to update admin account.') }
  }
  if (loading) return <div className="flex justify-center py-20"><Loader2 className="h-8 w-8 animate-spin text-primary-500" /></div>
  return <div className="max-w-2xl space-y-6">
    <div><h1 className="text-2xl font-bold">Settings</h1><p className="text-sm text-gray-500">Manage restaurant, weather location, preparation margin, and administrator account.</p></div>
    <form onSubmit={save} className="card space-y-4">
      <h2 className="text-lg font-semibold">Restaurant and weather settings</h2>
      <input className="input" placeholder="Restaurant name" value={form.name} onChange={e=>update('name',e.target.value)} required />
      <input className="input" placeholder="Address" value={form.address||''} onChange={e=>update('address',e.target.value)} />
      <div className="grid grid-cols-2 gap-4"><div><label className="text-sm"><MapPin className="h-4 w-4 inline" /> Latitude</label><input type="number" step="any" className="input mt-1" value={form.latitude} onChange={e=>update('latitude',e.target.value)} required /></div><div><label className="text-sm">Longitude</label><input type="number" step="any" className="input mt-1" value={form.longitude} onChange={e=>update('longitude',e.target.value)} required /></div></div>
      <input className="input" value={form.timezone} onChange={e=>update('timezone',e.target.value)} required />
      <div><label className="text-sm font-medium">Safety margin multiplier</label><input type="number" min="1" max="2" step="0.01" className="input mt-1" value={form.safety_margin} onChange={e=>update('safety_margin',e.target.value)} /><p className="text-xs text-gray-400 mt-1">1.05 means a 5% preparation margin.</p></div>
      {message && <p className="text-sm">{message}</p>}<button className="btn-primary flex gap-2"><Save className="h-4 w-4" /> Save Restaurant Settings</button>
    </form>
    {user?.role === 'admin' && <form onSubmit={saveAccount} className="card space-y-4">
      <h2 className="text-lg font-semibold"><UserRound className="inline h-5 w-5 mr-2" />Administrator account</h2>
      <div><label className="text-sm">Username</label><input className="input mt-1" minLength="3" value={account.username} onChange={e=>setAccount(a=>({...a,username:e.target.value}))} required /></div>
      <div><label className="text-sm">Current password (required to confirm changes)</label><input className="input mt-1" type="password" autoComplete="current-password" value={account.current_password} onChange={e=>setAccount(a=>({...a,current_password:e.target.value}))} required /></div>
      <div><label className="text-sm">New password (leave blank to keep current password)</label><input className="input mt-1" type="password" minLength="12" autoComplete="new-password" value={account.new_password} onChange={e=>setAccount(a=>({...a,new_password:e.target.value}))} placeholder="At least 12 characters" /></div>
      {accountMessage && <p className="text-sm" role="status">{accountMessage}</p>}<button className="btn-primary flex gap-2"><KeyRound className="h-4 w-4" /> Update Admin Account</button>
    </form>}
  </div>
}
