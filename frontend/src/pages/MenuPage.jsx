import { useEffect, useState } from 'react'
import { Plus, Edit3, ToggleLeft, ToggleRight, Loader2 } from 'lucide-react'
import api from '../services/api'

export default function MenuPage() {
  const [items, setItems] = useState([])
  const [categories, setCategories] = useState([])
  const [loading, setLoading] = useState(true)
  const [showForm, setShowForm] = useState(false)
  const [editingId, setEditingId] = useState(null)
  const [newCategory, setNewCategory] = useState('')
  const [categoryMessage, setCategoryMessage] = useState('')
  const [form, setForm] = useState({ item_code: '', name: '', category_id: '', unit: 'portion', description: '' })

  const load = async () => {
  setLoading(true)

  try {
    const [itemsRes, catsRes] = await Promise.all([
      api.get('/menu?active_only=true'),
      api.get('/categories'),
    ])

    setItems(itemsRes.data)
    setCategories(catsRes.data)
  } catch (error) {
    console.error('Failed to load menu:', error)
  } finally {
    setLoading(false)
  }
}
  useEffect(() => { load().catch(() => setLoading(false)) }, [])

  const submit = async (e) => {
    e.preventDefault()
    const payload = { ...form, category_id: Number(form.category_id) }
    if (editingId) {
      await api.put(`/menu/${editingId}`, payload)
    } else {
      await api.post('/menu', payload)
    }
    setForm({ item_code: '', name: '', category_id: '', unit: 'portion', description: '' })
    setEditingId(null)
    setShowForm(false); await load()
  }

  const edit = (item) => {
    setForm({ item_code: item.item_code, name: item.name, category_id: String(item.category_id), unit: item.unit, description: item.description || '' })
    setEditingId(item.id)
    setShowForm(true)
  }

  const toggle = async (item) => {
    await api.patch(`/menu/${item.id}/status`, { is_active: !item.is_active })
    await load()
  }

  const addCategory = async (e) => {
    e.preventDefault()
    setCategoryMessage('')
    try {
      await api.post('/categories', { name: newCategory })
      setNewCategory('')
      setCategoryMessage('Category created.')
      await load()
    } catch (err) {
      setCategoryMessage(err.response?.data?.detail || 'Could not create category.')
    }
  }

  if (loading) return <div className="flex justify-center py-20"><Loader2 className="h-8 w-8 animate-spin text-primary-500" /></div>

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center"><div><h1 className="text-2xl font-bold">Menu Management</h1><p className="text-sm text-gray-500">Manage traditional and modern menu items</p></div>
        <button className="btn-primary flex items-center gap-2" onClick={() => { setEditingId(null); setForm({ item_code: '', name: '', category_id: '', unit: 'portion', description: '' }); setShowForm(!showForm) }}><Plus className="h-4 w-4" /> Add Item</button></div>
      <form onSubmit={addCategory} className="card flex flex-wrap items-end gap-3">
        <div className="min-w-60 flex-1"><label className="text-sm font-medium">Add menu category</label><input className="input mt-1" placeholder="e.g. Traditional, Modern" value={newCategory} onChange={e => setNewCategory(e.target.value)} required /></div>
        <button className="btn-secondary">Add Category</button>
        {categoryMessage && <p className="w-full text-sm text-gray-600">{categoryMessage}</p>}
      </form>
      {showForm && <form onSubmit={submit} className="card grid md:grid-cols-2 gap-4">
        {!editingId && <input className="input" placeholder="Item code (e.g. TRAD_001)" value={form.item_code} onChange={e => setForm({...form,item_code:e.target.value})} required />}
        <input className="input" placeholder="Item name" value={form.name} onChange={e => setForm({...form,name:e.target.value})} required />
        <select className="input" value={form.category_id} onChange={e => setForm({...form,category_id:e.target.value})} required><option value="">Category</option>{categories.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
        <select className="input" value={form.unit} onChange={e => setForm({...form,unit:e.target.value})}><option>portion</option><option>piece</option><option>plate</option><option>kg</option><option>cup</option><option>glass</option><option>bottle</option></select>
        <input className="input md:col-span-2" placeholder="Description (optional)" value={form.description} onChange={e => setForm({...form,description:e.target.value})} />
        <button className="btn-primary md:col-span-2">{editingId ? 'Update Menu Item' : 'Save Menu Item'}</button>
      </form>}
      <div className="card overflow-x-auto"><table className="w-full text-sm">
        <thead><tr className="border-b text-left text-gray-500"><th className="py-3">Code</th><th>Name</th><th>Category</th><th>Unit</th><th>Status</th><th>Actions</th></tr></thead>
        <tbody>{items.map(item => <tr key={item.id} className="border-b last:border-0"><td className="py-3">{item.item_code}</td><td className="font-medium">{item.name}</td><td>{item.category_name}</td><td>{item.unit}</td><td><span className={item.is_active ? 'badge-green' : 'badge-yellow'}>{item.is_active ? 'Active' : 'Inactive'}</span></td><td className="flex items-center"><button className="p-2" onClick={() => edit(item)} title="Edit item"><Edit3 className="h-4 w-4" /></button><button className="p-2" onClick={() => toggle(item)} title="Toggle status">{item.is_active ? <ToggleRight /> : <ToggleLeft />}</button></td></tr>)}</tbody>
      </table></div>
    </div>
  )
}
