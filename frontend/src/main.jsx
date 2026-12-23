import React, { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import Resumes from './Resumes'
import Analytics from './Analytics'
import ThemePicker from './ThemePicker'
import { animateNavigation } from './motion'
import './style.css'

const statuses = ['Applied', 'OA', 'Interview', 'Offer', 'Rejected', 'Withdrawn', 'Ghosted']
const today = () => {
  const d = new Date()
  return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join('-')
}
const blank = () => ({ company: '', role: '', location: '', link: '', source: '', date_applied: today(), status: 'Applied', resume_version_id: '', notes: '' })
const formatDate = value => new Date(value + 'T12:00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
const conversionPrompt = `Convert the attached internship spreadsheet into an import-ready .xlsx workbook for AppTracker.
Use one worksheet with the first row containing these exact headers in order
Company name, Role, Date applied, Status, Source, Link, Resume version.
Include one application per row. Preserve the original information and URLs. Use Excel dates or YYYY-MM-DD. Allowed statuses are Applied, OA, Interview, Offer, Rejected, Withdrawn, and Ghosted. Map only clearly equivalent statuses. Leave optional Source, Link, and Resume version blank if missing. Do not invent missing information. Flag rows with missing required fields or unclear statuses for my review before exporting the final workbook. Return the .xlsx file.`
const metricLabels = { response: 'Response', oa: 'OA', interview: 'Interview', offer: 'Offer' }
const mainPages = ['home', 'applications', 'stats', 'resumes']

function RevealRow({ children }) {
  const row = useRef(null)
  const [visible, setVisible] = useState(false)
  useEffect(() => {
    if (!('IntersectionObserver' in window) || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setVisible(true)
      return
    }
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) {
        setVisible(true)
        observer.disconnect()
      }
    }, { threshold: 0.1 })
    if (row.current) observer.observe(row.current)
    return () => observer.disconnect()
  }, [])
  return <tr ref={row} className={'application-row' + (visible ? ' is-visible' : '')}>{children}</tr>
}

function InlineText({ value, label, onSave, display, type = 'text', multiline = false }) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState('')
  const committing = useRef(false)

  function begin() {
    committing.current = false
    setDraft(value ?? '')
    setEditing(true)
  }
  async function commit() {
    if (committing.current) return
    committing.current = true
    if (draft === (value ?? '')) {
      setEditing(false)
      return
    }
    const saved = await onSave(draft)
    if (saved) setEditing(false)
    else committing.current = false
  }
  function onKeyDown(e) {
    if (e.key === 'Escape') {
      e.stopPropagation()
      committing.current = true
      setEditing(false)
    } else if (e.key === 'Enter' && !multiline) {
      e.preventDefault()
      e.currentTarget.blur()
    }
  }
  if (!editing) return <button type="button" className="cell-value" aria-label={label} onClick={begin}>{display ?? (value || '—')}</button>
  const props = { autoFocus: true, 'aria-label': label, value: draft, onChange: e => setDraft(e.target.value), onBlur: commit, onKeyDown }
  return multiline ? <textarea className="cell-input" rows="3" {...props} /> : <input className="cell-input" type={type} {...props} />
}

function InlineSelect({ value, label, options, onSave }) {
  const [current, setCurrent] = useState(value ?? '')
  const [saving, setSaving] = useState(false)
  useEffect(() => setCurrent(value ?? ''), [value])
  async function change(e) {
    const next = e.target.value
    setCurrent(next)
    setSaving(true)
    const saved = await onSave(next)
    if (!saved) setCurrent(value ?? '')
    setSaving(false)
  }
  return <select className="cell-select" aria-label={label} value={current} disabled={saving} onChange={change}>
    {options.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
  </select>
}

function StatsView({ stats }) {
  if (!stats) return <p className="muted">Loading statistics…</p>
  return <section className="statsview">
    <div className="intro"><div><div className="eyebrow">SEARCH WORKSPACE</div><h1>Statistics</h1>
      <p>Rates use all applications as the denominator and count each application once per milestone.</p></div></div>
    <div className="definition"><strong>What counts as a response?</strong>
      <p>An OA, interview, offer, or rejection counts. Automatic confirmation emails, withdrawals, and Ghosted do not count on their own. Status history preserves earlier milestones.</p></div>
    <h2>Overall · {stats.overall.total} applications</h2>
    <div className="statcards">{Object.entries(metricLabels).map(([key, label]) => {
      const metric = stats.overall.metrics[key]
      return <div className="statcard" key={key}><span>{label} rate</span><strong>{(metric.rate * 100).toFixed(1)}%</strong><small>{metric.count} / {stats.overall.total} applications</small></div>
    })}</div>
    <section className="panel"><div className="panelhead"><h2>By resume version</h2></div>
      <div className="tablewrap"><table><thead><tr><th>Resume version</th><th>Applications</th>{Object.values(metricLabels).map(label => <th key={label}>{label}</th>)}</tr></thead>
        <tbody>{stats.by_version.map(group => <tr key={group.id ?? 'none'}><td><strong>{group.name}</strong></td><td>{group.total}</td>
          {Object.keys(metricLabels).map(key => <td key={key}>{(group.metrics[key].rate * 100).toFixed(1)}% <small>{group.metrics[key].count} / {group.total}</small></td>)}</tr>)}</tbody></table></div>
      {!stats.by_version.length && <p className="empty muted">No resume versions yet.</p>}
    </section>
  </section>
}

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
  const appsRef = useRef([])
  const saveQueues = useRef(new Map())
  const [versions, setVersions] = useState([])
  const [editor, setEditor] = useState(null)
  const [detailRows, setDetailRows] = useState(() => new Set())
  const [selected, setSelected] = useState(() => new Set())
  const [deleteIds, setDeleteIds] = useState(null)
  const [history, setHistory] = useState(null)
  const [filter, setFilter] = useState('All')
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [versionName, setVersionName] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [view, setView] = useState('home')
  const [direction, setDirection] = useState(null)
  const [homeReady, setHomeReady] = useState(true)
  const navigationId = useRef(0)
  const [stats, setStats] = useState(null)
  const [importOpen, setImportOpen] = useState(false)
  const [copied, setCopied] = useState(false)
  const fileInput = useRef(null)

  function navigate(next) {
    if (next === view) return
    const id = ++navigationId.current
    const dir = mainPages.indexOf(next) > mainPages.indexOf(view) ? 'forward' : 'backward'
    animateNavigation('horizontal', dir, () => {
      if (next === 'home') setHomeReady(false)
      setDirection(document.startViewTransition ? null : dir)
      setView(next)
      window.scrollTo(0, 0)
    }, next).then(() => {
      if (next === 'home' && navigationId.current === id) setHomeReady(true)
    })
  }

  async function refresh() {
    const [a, v, s] = await Promise.all([api('/applications'), api('/resume-versions'), api('/stats')])
    appsRef.current = a
    setApps(a)
    setVersions(v)
    setStats(s)
  }
  useEffect(() => {
    refresh().catch(e => setError(e.message)).finally(() => setLoading(false))
  }, [])
  useEffect(() => {
    const onKey = e => { if (e.key === 'Escape') { setEditor(null); setHistory(null); setImportOpen(false); setDeleteIds(null); setError('') } }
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
      setImportOpen(false)
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  async function copyPrompt() {
    try {
      await navigator.clipboard.writeText(conversionPrompt)
      setCopied(true)
    } catch {
      setCopied(false)
      setError('Copy is unavailable. Select the prompt text and copy it manually.')
    }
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
    setDeleteIds([app.id])
  }
  function toggleSelected(id) {
    setSelected(previous => {
      const next = new Set(previous)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }
  function toggleVisible() {
    setSelected(previous => {
      const next = new Set(previous)
      const allVisible = visible.every(a => next.has(a.id))
      visible.forEach(a => allVisible ? next.delete(a.id) : next.add(a.id))
      return next
    })
  }
  async function saveCell(id, field, value) {
    const previous = saveQueues.current.get(id) || Promise.resolve()
    const request = previous.then(async () => {
      setError('')
      try {
        const application = appsRef.current.find(a => a.id === id)
        if (!application) throw new Error('Application not found. Refresh the list and try again.')
        const { company, role, location, link, source, date_applied, status, notes, resume_version_id } = application
        const payload = { company, role, location, link, source, date_applied, status, notes, resume_version_id, [field]: value }
        const result = await api('/applications/' + id, { method: 'PUT', body: JSON.stringify(payload) })
        const next = appsRef.current.map(a => a.id === id ? result : a)
        appsRef.current = next
        setApps(next)
        api('/stats').then(setStats).catch(e => setError(e.message))
        return true
      } catch (e) {
        setError(e.message)
        return false
      }
    })
    saveQueues.current.set(id, request)
    const saved = await request
    if (saveQueues.current.get(id) === request) saveQueues.current.delete(id)
    return saved
  }
  function toggleDetails(id) {
    setDetailRows(previous => {
      const next = new Set(previous)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }
  async function confirmDelete() {
    setBusy(true)
    setError('')
    const ids = [...deleteIds]
    try {
      const { deleted: count } = await api('/applications/bulk-delete', { method: 'POST', body: JSON.stringify({ ids }) })
      const deleted = new Set(ids)
      setApps(previous => previous.filter(a => !deleted.has(a.id)))
      setSelected(previous => new Set([...previous].filter(id => !deleted.has(id))))
      setDeleteIds(null)
      setNotice(`Deleted ${count} application${count === 1 ? '' : 's'}.`)
      await refresh()
    } catch (e) { setDeleteIds(null); setError(e.message) } finally { setBusy(false) }
  }
  const visible = apps.filter(a => (filter === 'All' || a.status === filter) &&
    [a.company, a.role, a.location].some(s => s.toLowerCase().includes(query.toLowerCase())))
  const allVisibleSelected = visible.length > 0 && visible.every(a => selected.has(a.id))
  const selectAllRef = useRef(null)
  useEffect(() => {
    if (selectAllRef.current) selectAllRef.current.indeterminate = !allVisibleSelected && visible.some(a => selected.has(a.id))
  }, [selected, visible, allVisibleSelected])

  return <main>
    <header className="top">
      <div className="brand"><span className="mark">AT</span><span>AppTracker</span></div>
      <nav className="nav"><button className={view === 'home' ? 'active' : ''} onClick={() => navigate('home')}>Home</button>
        <button className={view === 'applications' ? 'active' : ''} onClick={() => navigate('applications')}>Applications</button>
        <button className={view === 'stats' ? 'active' : ''} onClick={() => navigate('stats')}>Statistics</button>
        <button className={view === 'resumes' ? 'active' : ''} onClick={() => navigate('resumes')}>Resumes</button></nav>
      <ThemePicker />
    </header>
    <div key={view} className="main-screen" data-page={view} data-direction={direction}>
    {view === 'home' ? <>
      <div className="intro"><div><div className="eyebrow">SEARCH WORKSPACE</div><h1>Dashboard</h1>
        <p>Track your application activity and progress.</p></div></div>
      {error && <div className="error">{error}</div>}
      {stats ? <Analytics stats={stats} waiting={!homeReady} /> : <p className="muted">Loading dashboard…</p>}
    </> : view === 'resumes' ? <Resumes api={api} versions={versions} refresh={refresh} /> :
      view === 'stats' ? <>{error && <div className="error">{error}</div>}<StatsView stats={stats} /></> : <>
    <section className="intro">
      <div><div className="eyebrow">SEARCH WORKSPACE</div><h1>Applications</h1>
        <p>Keep your internship search organized in one place.</p></div>
      <div className="toolbar">
        <button disabled={busy} onClick={() => { setImportOpen(true); setCopied(false); setError('') }}>Import Excel</button>
        <a className="button" href="/api/spreadsheet/export" download>Export Excel</a>
        <button className="primary" disabled={busy} onClick={() => openEditor()}>＋ Add application</button>
      </div>
    </section>
    {importOpen && <div className="overlay" onMouseDown={e => { if (e.target === e.currentTarget) setImportOpen(false) }}>
      <div className="dialog importdialog" role="dialog" aria-modal="true" aria-label="Import Excel">
        <div className="dialoghead"><h2>Import Excel</h2><button className="close" onClick={() => setImportOpen(false)} aria-label="Close">×</button></div>
        <p>Upload an .xlsx workbook up to 10 MB. Import adds rows to your tracker, including duplicates.</p>
        <h3>Spreadsheet requirements</h3>
        <ul><li>Use the first worksheet selected as active, with headers in row 1.</li>
          <li>Required columns are Company name, Role, Date applied, and Status.</li>
          <li>Optional columns are Source, Link, and Resume version.</li>
          <li>Use Excel dates or YYYY-MM-DD. Status must be Applied, OA, Interview, Offer, Rejected, Withdrawn, or Ghosted.</li></ul>
        <h3>Convert a spreadsheet with an LLM</h3>
        <p>Copy this prompt and attach your spreadsheet to your preferred LLM. Review its output before importing.</p>
        <textarea className="prompt" aria-label="Spreadsheet conversion prompt" readOnly value={conversionPrompt} rows="8" />
        <div className="footer"><button onClick={copyPrompt}>{copied ? 'Copied' : 'Copy prompt'}</button>
          <input ref={fileInput} type="file" accept=".xlsx" hidden onChange={importFile} />
          <button className="primary" disabled={busy} onClick={() => fileInput.current.click()}>Choose workbook</button></div>
        {error && <div className="error">{error}</div>}
      </div>
    </div>}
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
      {!!apps.length && <div className="selectionbar">
        <span className="muted">{selected.size} selected</span>
        <button disabled={busy} onClick={() => setSelected(new Set(apps.map(a => a.id)))}>Select all applications</button>
        <button disabled={!selected.size || busy} onClick={() => setSelected(new Set())}>Clear selection</button>
        <button className="danger" disabled={!selected.size || busy} onClick={() => setDeleteIds([...selected])}>Delete selected</button>
      </div>}
      {error && !editor && <div className="error">{error}</div>}
      {loading ? <div className="empty">Loading applications…</div> : visible.length === 0 ?
        <div className="empty"><div className="emptyicon">▤</div><h3>{apps.length ? 'No matching applications' : 'No applications yet'}</h3>
          <p>{apps.length ? 'Try another search or status filter.' : 'Add your first application to start tracking your search.'}</p>
          {!apps.length && <button className="primary" onClick={() => openEditor()}>＋ Add application</button>}</div>
        : <div className="tablewrap"><table><thead><tr>
          <th><input ref={selectAllRef} className="rowcheck" type="checkbox" aria-label="Select all shown applications" checked={allVisibleSelected} disabled={busy} onChange={toggleVisible} /></th>
          <th>Company / role</th><th>Location</th><th>Applied</th><th>Status</th><th>Source</th><th>Resume</th><th>Actions</th></tr></thead>
          <tbody>{visible.map(a => {
            const saveField = field => value => saveCell(a.id, field, value)
            const text = (field, label, props = {}) => <InlineText value={a[field]} label={label + ' for ' + a.company}
              onSave={saveField(field)} {...props} />
            return <React.Fragment key={a.id}>
              <RevealRow>
                <td><input className="rowcheck" type="checkbox" aria-label={'Select ' + a.company + ' ' + a.role}
                  checked={selected.has(a.id)} disabled={busy} onChange={() => toggleSelected(a.id)} /></td>
                <td><div className="cell-company">{text('company', 'Company')}<small>{text('role', 'Role')}</small></div></td>
                <td>{text('location', 'Location')}</td>
                <td>{text('date_applied', 'Date applied', { type: 'date', display: formatDate(a.date_applied) })}</td>
                <td><InlineSelect label={'Status for ' + a.company} value={a.status}
                  options={statuses.map(s => ({ value: s, label: s }))} onSave={saveField('status')} /></td>
                <td>{text('source', 'Source')}</td>
                <td><InlineSelect label={'Resume for ' + a.company} value={a.resume_version_id}
                  options={[{ value: '', label: 'None' }, ...versions.map(v => ({ value: v.id, label: v.name }))]}
                  onSave={value => saveCell(a.id, 'resume_version_id', value ? Number(value) : null)} /></td>
                <td><div className="actions"><button disabled={busy} aria-expanded={detailRows.has(a.id)} onClick={() => toggleDetails(a.id)}>Details</button>
                  <button disabled={busy} onClick={() => setHistory(a)}>History</button>
                  <button disabled={busy} className="danger" onClick={() => remove(a)}>Delete</button></div></td>
              </RevealRow>
              {detailRows.has(a.id) && <tr className="inline-details"><td colSpan="8"><div className="inline-detail-fields">
                <div><strong>Application link</strong>{text('link', 'Application link', { type: 'url' })}
                  {/^https?:\/\//i.test(a.link) && <a href={a.link} target="_blank" rel="noreferrer">Open link</a>}</div>
                <div><strong>Notes</strong>{text('notes', 'Notes', { multiline: true })}</div>
              </div></td></tr>}
            </React.Fragment>
          })}</tbody></table></div>}
    </section>
    </>}
    </div>
    {deleteIds && <div className="overlay" onMouseDown={e => { if (e.target === e.currentTarget && !busy) setDeleteIds(null) }}>
      <div className="dialog" role="alertdialog" aria-modal="true" aria-label="Confirm deletion">
        <div className="dialoghead"><h2>Delete {deleteIds.length === 1 ? 'application' : 'applications'}?</h2></div>
        <p>This will permanently delete {deleteIds.length === 1 ? 'the application and its history' : `these ${deleteIds.length} applications and their histories`}.</p>
        <div className="footer"><button disabled={busy} onClick={() => setDeleteIds(null)}>Cancel</button>
          <button className="primary" disabled={busy} onClick={confirmDelete}>{busy ? 'Deleting…' : 'Delete'}</button></div>
      </div>
    </div>}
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
