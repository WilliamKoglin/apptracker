import React, { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'

const statuses = ['Applied', 'OA', 'Interview', 'Offer', 'Rejected', 'Withdrawn', 'Ghosted']
const today = () => {
  const d = new Date()
  return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join('-')
}
const blank = () => ({ company: '', role: '', location: '', link: '', source: '', date_applied: today(), status: 'Applied', resume_version_id: '', notes: '' })
const formatDate = value => new Date(value + 'T12:00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })

async function api(path, options = {}) {
  const response = await fetch('/api' + path, {
    ...options, headers: { 'Content-Type': 'application/json', ...options.headers },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    throw new Error(typeof body.detail === 'string' ? body.detail : 'Could not complete the request.')
  }
  return response.status === 204 ? null : response.json()
}

function App() {
  const [apps, setApps] = useState([])
  const [versions, setVersions] = useState([])
  const [editor, setEditor] = useState(null)
  const [history, setHistory] = useState(null)
  const [filter, setFilter] = useState('All')
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [versionName, setVersionName] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const fileInput = useRef(null)

  async function refresh() {
    const [a, v] = await Promise.all([api('/applications'), api('/resume-versions')])
    setApps(a)
    setVersions(v)
  }
  useEffect(() => {
    refresh().catch(e => setError(e.message)).finally(() => setLoading(false))
  }, [])
  useEffect(() => {
    const onKey = e => { if (e.key === 'Escape') { setEditor(null); setHistory(null); setError('') } }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  function openEditor(app = null) {
    setError('')
    setVersionName('')
    setEditor(app ? { ...app, resume_version_id: app.resume_version_id ?? '' } : blank())
  }
  function field(name, value) { setEditor(prev => ({ ...prev, [name]: value })) }
  async function save(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const { company, role, location, link, source, date_applied, status, notes, resume_version_id } = editor
      const payload = { company, role, location, link, source, date_applied, status, notes, resume_version_id: resume_version_id ? Number(resume_version_id) : null }
      await api('/applications' + (editor.id ? '/' + editor.id : ''), { method: editor.id ? 'PUT' : 'POST', body: JSON.stringify(payload) })
      await refresh()
      setEditor(null)
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  async function importFile(e) {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    if (!window.confirm('Import applications from this workbook? Rows will be added to your existing applications, including duplicates.')) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const response = await fetch('/api/spreadsheet/import', { method: 'POST', body: file })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail || 'Import failed.')
      await refresh()
      setFilter('All')
      setQuery('')
      setNotice(`Imported ${result.imported} applications.`)
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  async function addVersion() {
    if (!versionName.trim()) return
    try {
      const version = await api('/resume-versions', { method: 'POST', body: JSON.stringify({ name: versionName }) })
      setVersions(prev => [...prev, version].sort((a, b) => a.name.localeCompare(b.name)))
      field('resume_version_id', version.id)
      setVersionName('')
      setError('')
    } catch (e) { setError(e.message) }
  }
  async function remove(app) {
    if (!window.confirm(`Delete the application for ${app.role} at ${app.company}? Its history will also be deleted.`)) return
    try {
      await api('/applications/' + app.id, { method: 'DELETE' })
      await refresh()
      setError('')
    } catch (e) { setError(e.message) }
  }
  const visible = apps.filter(a => (filter === 'All' || a.status === filter) &&
    [a.company, a.role, a.location].some(s => s.toLowerCase().includes(query.toLowerCase())))

  return <main>
    <header className="top">
      <div className="brand"><span className="mark">IT</span><span>AppTracker</span></div>
      <span className="local"><i /> Local workspace</span>
    </header>
    <section className="intro">
      <div><div className="eyebrow">SEARCH WORKSPACE</div><h1>Applications</h1>
        <p>Keep your internship search organized in one place.</p></div>
      <div className="toolbar">
        <input ref={fileInput} type="file" accept=".xlsx" hidden onChange={importFile} />
        <button disabled={busy} onClick={() => fileInput.current.click()}>Import Excel</button>
        <a className="button" href="/api/spreadsheet/export" download>Export Excel</a>
        <button className="primary" onClick={() => openEditor()}>＋ Add application</button>
      </div>
    </section>
    {notice && <div className="notice" role="status">{notice} <button onClick={() => setNotice('')} aria-label="Dismiss">×</button></div>}
    <section className="overview" aria-label="Application counts">
      {['All', ...statuses].map(s => <button key={s} className={'metric ' + (filter === s ? 'selected' : '')} onClick={() => setFilter(s)}>
        <span>{s === 'All' ? 'Total' : s}</span><strong>{s === 'All' ? apps.length : apps.filter(a => a.status === s).length}</strong>
      </button>)}
    </section>
    <section className="panel">
      <div className="panelhead"><div><h2>Application list</h2><span className="muted">{visible.length} shown</span></div>
        <input className="search" aria-label="Search applications" placeholder="Search company, role, location" value={query} onChange={e => setQuery(e.target.value)} />
      </div>
      {error && !editor && <div className="error">{error}</div>}
      {loading ? <div className="empty">Loading applications…</div> : visible.length === 0 ?
        <div className="empty"><div className="emptyicon">▤</div><h3>{apps.length ? 'No matching applications' : 'No applications yet'}</h3>
          <p>{apps.length ? 'Try another search or status filter.' : 'Add your first application to start tracking your search.'}</p>
          {!apps.length && <button className="primary" onClick={() => openEditor()}>＋ Add application</button>}</div>
        : <div className="tablewrap"><table><thead><tr><th>Company / role</th><th>Location</th><th>Applied</th><th>Status</th><th>Source</th><th>Resume</th><th>Actions</th></tr></thead>
          <tbody>{visible.map(a => <tr key={a.id}>
            <td><strong>{/^https?:\/\//i.test(a.link) ? <a href={a.link} target="_blank" rel="noreferrer">{a.company}</a> : a.company}</strong><small>{a.role}</small></td><td>{a.location || '—'}</td><td>{formatDate(a.date_applied)}</td>
            <td><span className={'badge s-' + a.status.toLowerCase()}>{a.status}</span></td><td>{a.source || '—'}</td><td>{a.resume_version || '—'}</td>
            <td><div className="actions"><button onClick={() => setHistory(a)}>History</button><button onClick={() => openEditor(a)}>Edit</button><button className="danger" onClick={() => remove(a)}>Delete</button></div></td>
          </tr>)}</tbody></table></div>}
    </section>
    {editor && <div className="overlay" onMouseDown={e => { if (e.target === e.currentTarget) setEditor(null) }}>
      <div className="dialog" role="dialog" aria-modal="true" aria-label="Application editor">
        <div className="dialoghead"><h2>{editor.id ? 'Edit application' : 'Add application'}</h2><button className="close" onClick={() => setEditor(null)} aria-label="Close">×</button></div>
        <form onSubmit={save}>
          <div className="fields">
            {['company', 'role', 'location', 'link', 'source'].map(k => <label key={k}>{({company:'Company', role:'Role', location:'Location', link:'Application link', source:'Source'})[k]}
              <input autoFocus={k === 'company'} required={k === 'company' || k === 'role'} type={k === 'link' ? 'url' : 'text'} value={editor[k] || ''} onChange={e => field(k, e.target.value)} placeholder={k === 'link' ? 'https://…' : ''} /></label>)}
            <label>Date applied<input required type="date" value={editor.date_applied} onChange={e => field('date_applied', e.target.value)} /></label>
            <label>Status<select value={editor.status} onChange={e => field('status', e.target.value)}>{statuses.map(s => <option key={s}>{s}</option>)}</select></label>
            <label className="full">Resume version<select value={editor.resume_version_id} onChange={e => field('resume_version_id', e.target.value)}>
              <option value="">None selected</option>{versions.map(v => <option key={v.id} value={v.id}>{v.name}</option>)}</select></label>
            <div className="versionadd full"><input aria-label="New resume version name" placeholder="New version name" value={versionName} onChange={e => setVersionName(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); addVersion() } }} />
              <button type="button" onClick={addVersion}>Add version</button></div>
            <label className="full">Notes<textarea rows="3" value={editor.notes} onChange={e => field('notes', e.target.value)} /></label>
          </div>
          {error && <div className="error">{error}</div>}
          <div className="footer"><button type="button" onClick={() => setEditor(null)}>Cancel</button><button className="primary" disabled={busy}>Save application</button></div>
        </form>
      </div>
    </div>}
    {history && <div className="overlay" onMouseDown={e => { if (e.target === e.currentTarget) setHistory(null) }}>
      <div className="dialog" role="dialog" aria-modal="true" aria-label="Status history">
        <div className="dialoghead"><h2>Status history</h2><button className="close" onClick={() => setHistory(null)} aria-label="Close">×</button></div>
        <p className="muted">{history.role} · {history.company}</p>
        <ul className="timeline">{history.history.map(h => <li key={h.id}><span className={'badge s-' + h.status.toLowerCase()}>{h.status}</span>
          <span>{new Date(h.changed_at).toLocaleString()} · {h.source}</span></li>)}</ul>
      </div>
    </div>}
  </main>
}

createRoot(document.getElementById('root')).render(<App />)
