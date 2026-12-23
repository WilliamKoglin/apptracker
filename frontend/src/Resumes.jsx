import React, { useEffect, useState } from 'react'
import { animateNavigation } from './motion'

const emptyProject = () => ({ name: '', start: '', end: '', techstack: '', bullets: [], latex_bullets: false })

function ResumeEditor({ version, api, onClose, onSaved }) {
  const [name, setName] = useState(version.name)
  const [mode, setMode] = useState('keep')
  const [latex, setLatex] = useState('')
  const [file, setFile] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (version.kind !== 'latex' && !version.original_filename?.toLowerCase().endsWith('.tex')) return
    let active = true
    fetch('/api/resumes/' + version.id + '/content')
      .then(response => { if (!response.ok) throw new Error('Could not load existing LaTeX.'); return response.text() })
      .then(content => { if (active) setLatex(previous => previous || content) })
      .catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [version.id, version.kind, version.original_filename])

  async function save(e) {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      if (mode === 'file') {
        if (!file || !/\.(pdf|tex)$/i.test(file.name)) throw new Error('Choose a PDF or .tex file.')
        const params = new URLSearchParams({ name, filename: file.name })
        const response = await fetch('/api/resumes/' + version.id + '/upload?' + params, { method: 'PUT', body: file })
        const result = await response.json()
        if (!response.ok) throw new Error(result.detail || 'Replacement failed.')
      } else {
        await api('/resumes/' + version.id, {
          method: 'PUT', body: JSON.stringify({ name, ...(mode === 'latex' ? { latex } : {}) }),
        })
      }
      await onSaved()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  return <div className="overlay" onMouseDown={e => { if (e.target === e.currentTarget && !busy) onClose() }}>
    <div className="dialog" role="dialog" aria-modal="true" aria-label="Edit resume version">
      <div className="dialoghead"><h2>Edit resume version</h2><button className="close" disabled={busy} onClick={onClose} aria-label="Close">×</button></div>
      <form className="stack" onSubmit={save}>
        <label>Version name<input autoFocus required maxLength="120" value={name} onChange={e => setName(e.target.value)} /></label>
        <label>Resume content<select value={mode} onChange={e => setMode(e.target.value)}>
          <option value="keep">Keep current content</option>
          <option value="latex">Replace with LaTeX</option>
          <option value="file">Replace with PDF or .tex file</option>
        </select></label>
        {mode === 'latex' && <label>LaTeX<textarea className="code" rows="8" required value={latex} onChange={e => setLatex(e.target.value)} /></label>}
        {mode === 'file' && <label>Replacement file<input type="file" accept=".pdf,.tex" required onChange={e => setFile(e.target.files[0] || null)} />
          <span className="muted">Maximum 10 MB</span></label>}
        <p className="muted">The updated name and content apply to all applications using this version.</p>
        {error && <div className="error" role="alert">{error}</div>}
        <div className="footer"><button type="button" disabled={busy} onClick={onClose}>Cancel</button>
          <button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Save changes'}</button></div>
      </form>
    </div>
  </div>
}

export default function Resumes({ api, versions, refresh }) {
  const [tab, setTab] = useState('versions')
  const [direction, setDirection] = useState(null)
  const [projects, setProjects] = useState([])
  const [editing, setEditing] = useState(null)
  const [selected, setSelected] = useState([])
  const [output, setOutput] = useState('')
  const [versionName, setVersionName] = useState('')
  const [latex, setLatex] = useState('')
  const [file, setFile] = useState(null)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [resumeEdit, setResumeEdit] = useState(null)
  const [resumeDelete, setResumeDelete] = useState(null)

  async function loadProjects() { setProjects(await api('/projects')) }
  useEffect(() => { loadProjects().catch(e => setError(e.message)) }, [])
  function clearMessages() { setError(''); setMessage('') }
  function changeTab(next) {
    if (next === tab) return
    const order = ['versions', 'projects', 'builder']
    const dir = order.indexOf(next) > order.indexOf(tab) ? 'forward' : 'backward'
    animateNavigation('vertical', dir, () => {
      setDirection(document.startViewTransition ? null : dir)
      setTab(next)
      clearMessages()
      window.scrollTo(0, 0)
    })
  }
  function projectField(key, value) { setEditing(p => ({ ...p, [key]: value })) }
  function invalidate() { setOutput('') }

  async function saveProject(e) {
    e.preventDefault()
    clearMessages()
    try {
      const { id, ...data } = editing
      await api('/projects' + (id ? '/' + id : ''), { method: id ? 'PUT' : 'POST', body: JSON.stringify(data) })
      await loadProjects()
      setEditing(null)
      invalidate()
      setMessage('Project saved.')
    } catch (e) { setError(e.message) }
  }
  async function deleteProject(project) {
    if (!window.confirm(`Delete ${project.name}?`)) return
    clearMessages()
    try {
      await api('/projects/' + project.id, { method: 'DELETE' })
      setSelected(ids => ids.filter(id => id !== project.id))
      await loadProjects()
      invalidate()
      setMessage('Project deleted.')
    } catch (e) { setError(e.message) }
  }
  function toggle(id) {
    setSelected(ids => ids.includes(id) ? ids.filter(x => x !== id) : [...ids, id])
    invalidate()
  }
  function move(index, delta) {
    setSelected(ids => {
      const next = [...ids]
      const target = index + delta
      if (target < 0 || target >= next.length) return ids
      ;[next[index], next[target]] = [next[target], next[index]]
      return next
    })
    invalidate()
  }
  async function generate() {
    clearMessages()
    try {
      const result = await api('/projects/latex', { method: 'POST', body: JSON.stringify({ ids: selected }) })
      setOutput(result.latex)
    } catch (e) { setError(e.message) }
  }
  async function copyOutput() {
    clearMessages()
    try { await navigator.clipboard.writeText(output); setMessage('LaTeX copied.') }
    catch { setError('Select the generated text and copy it manually.') }
  }
  async function saveVersion(e) {
    e.preventDefault()
    clearMessages()
    setBusy(true)
    try {
      if (tab === 'versions' && file) {
        const params = new URLSearchParams({ name: versionName, filename: file.name })
        const response = await fetch('/api/resumes/upload?' + params, { method: 'POST', body: file })
        const result = await response.json()
        if (!response.ok) throw new Error(result.detail || 'Upload failed.')
      } else {
        await api('/resumes', { method: 'POST', body: JSON.stringify({ name: versionName, latex: tab === 'builder' ? output : latex }) })
      }
      await refresh()
      setVersionName('')
      setLatex('')
      setFile(null)
      setMessage('Resume version saved.')
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  function chooseFile(next) {
    clearMessages()
    if (next && !/\.(pdf|tex)$/i.test(next.name)) { setError('Choose a PDF or .tex file.'); return }
    setFile(next || null)
  }
  async function resumeSaved() {
    setResumeEdit(null)
    clearMessages()
    setMessage('Resume version updated.')
    try { await refresh() } catch (e) { setError('Saved, but the list could not refresh. ' + e.message) }
  }
  async function deleteResume() {
    clearMessages()
    setBusy(true)
    try {
      await api('/resumes/' + resumeDelete.id, { method: 'DELETE' })
      setResumeDelete(null)
      setMessage('Resume version deleted. Associated applications were kept.')
      try { await refresh() } catch (e) { setError('Deleted, but the list could not refresh. ' + e.message) }
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  return <section className="resumes">
    <div className="intro"><div><div className="eyebrow">SEARCH WORKSPACE</div><h1>Resumes</h1>
      <p>Store named versions and assemble project sections for Jake’s template.</p></div></div>
    <div className="subnav">{[['versions', 'Versions'], ['projects', 'Project library'], ['builder', 'LaTeX builder']].map(([key, label]) =>
      <button key={key} className={tab === key ? 'active' : ''} onClick={() => changeTab(key)}>{label}</button>)}</div>
    <div key={tab} className="resume-screen" data-direction={direction}>
    {error && <div className="error" role="alert">{error}</div>}
    {message && <div className="notice" role="status">{message}</div>}
    {tab === 'versions' && <>
      <section className="panel padded"><h2>Save a resume version</h2>
        <form onSubmit={saveVersion} className="stack">
          <label>Version name<input required maxLength="120" value={versionName} onChange={e => setVersionName(e.target.value)} placeholder="e.g. Software engineering" /></label>
          <div className="dropzone" onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); chooseFile(e.dataTransfer.files[0]) }}>
            <strong>Drop a PDF or .tex file here</strong><span className="muted">Up to 10 MB</span>
            <input type="file" accept=".pdf,.tex" onChange={e => chooseFile(e.target.files[0])} />
            {file && <div className="actions"><span>{file.name}</span><button type="button" onClick={() => setFile(null)}>Remove file</button></div>}
          </div>
          {!file && <label>Or paste LaTeX<textarea rows="8" className="code" value={latex} onChange={e => setLatex(e.target.value)} required placeholder="Paste your resume LaTeX" /></label>}
          <div><button className="primary" disabled={busy || (!file && !latex.trim())}>Save version</button></div>
        </form>
      </section>
      <section className="panel versionlist"><div className="panelhead"><h2>Saved versions</h2></div>
        {versions.length ? <div className="tablewrap"><table><thead><tr><th>Version</th><th>Format</th><th>Saved</th><th>File</th><th>Actions</th></tr></thead>
          <tbody>{versions.map(v => <tr key={v.id}><td><strong>{v.name}</strong></td><td>{v.kind === 'latex' ? 'LaTeX' : v.kind === 'file' ? v.original_filename : 'Name only'}</td>
            <td>{v.created_at ? new Date(v.created_at).toLocaleDateString() : '—'}</td>
            <td>{v.kind ? <a className="button" href={'/api/resumes/' + v.id + '/content'} download>Download</a> : '—'}</td>
            <td><div className="actions"><button onClick={() => { clearMessages(); setResumeEdit(v) }}>Edit</button>
              <button className="danger" onClick={() => { clearMessages(); setResumeDelete(v) }}>Delete</button></div></td></tr>)}</tbody></table></div>
          : <p className="padded muted">No versions yet.</p>}
      </section>
    </>}
    {tab === 'projects' && <section className="panel padded">
      <div className="dialoghead"><h2>Project library</h2><button className="primary" onClick={() => { setEditing(emptyProject()); clearMessages() }}>Add project</button></div>
      {editing && <form className="stack projectform" onSubmit={saveProject}>
        <h3>{editing.id ? 'Edit project' : 'New project'}</h3>
        <div className="fields">
          <label className="full">Project name<input required value={editing.name} onChange={e => projectField('name', e.target.value)} /></label>
          <label>Start<input required placeholder="October 2026" value={editing.start} onChange={e => projectField('start', e.target.value)} /></label>
          <label>End<input placeholder="Present" value={editing.end} onChange={e => projectField('end', e.target.value)} /></label>
          <label className="full">Tech stack<input placeholder="Python, FastAPI, React" value={editing.techstack} onChange={e => projectField('techstack', e.target.value)} /></label>
          <label className="full">Bullet points, one per line<textarea rows="6" value={editing.bullets.join('\n')} onChange={e => projectField('bullets', e.target.value.split('\n'))} /></label>
        </div>
        <label className="checklabel"><input type="checkbox" checked={!!editing.latex_bullets} onChange={e => projectField('latex_bullets', e.target.checked)} /> Bullets contain LaTeX formatting</label>
        <div className="actions"><button className="primary">Save project</button><button type="button" onClick={() => setEditing(null)}>Cancel</button></div>
      </form>}
      {!projects.length && !editing && <p className="muted">Add a project to start your library.</p>}
      <div className="projectlist">{projects.map(p => <article key={p.id}>
        <div><strong>{p.name}</strong><p className="muted">{p.start} — {p.end || 'Present'} · {p.techstack}</p></div>
        <div className="actions"><button onClick={() => { setEditing({ ...p }); clearMessages() }}>Edit</button><button className="danger" onClick={() => deleteProject(p)}>Delete</button></div>
      </article>)}</div>
    </section>}
    {tab === 'builder' && <section className="panel padded stack">
      <h2>Generate a projects section</h2><p className="muted">Select projects, then arrange them in the desired order.</p>
      {!projects.length && <button onClick={() => changeTab('projects')}>Open project library</button>}
      <div className="projectchoices">{projects.map(p => <label className="checklabel" key={p.id}>
        <input type="checkbox" checked={selected.includes(p.id)} onChange={() => toggle(p.id)} />{p.name}</label>)}</div>
      {selected.length > 0 && <ol className="orderlist">{selected.map((id, index) => <li key={id}>
        <span>{projects.find(p => p.id === id)?.name}</span><div className="actions">
          <button disabled={index === 0} onClick={() => move(index, -1)}>Up</button>
          <button disabled={index === selected.length - 1} onClick={() => move(index, 1)}>Down</button></div></li>)}</ol>}
      <div><button className="primary" disabled={!selected.length} onClick={generate}>Generate LaTeX</button></div>
      {output && <>
        <label>Generated LaTeX<textarea className="code" rows="14" readOnly value={output} /></label>
        <div><button onClick={copyOutput}>Copy LaTeX</button></div>
        <form className="stack" onSubmit={saveVersion}>
          <label>Save as version<input required maxLength="120" value={versionName} onChange={e => setVersionName(e.target.value)} /></label>
          <div><button className="primary" disabled={busy}>Save version</button></div>
        </form>
      </>}
    </section>}
    </div>
    {resumeEdit && <ResumeEditor key={resumeEdit.id} version={resumeEdit} api={api} onClose={() => setResumeEdit(null)} onSaved={resumeSaved} />}
    {resumeDelete && <div className="overlay" onMouseDown={e => { if (e.target === e.currentTarget && !busy) setResumeDelete(null) }}>
      <div className="dialog" role="alertdialog" aria-modal="true" aria-label="Delete resume version">
        <div className="dialoghead"><h2>Delete {resumeDelete.name}?</h2></div>
        <p>Applications using this version will be kept, with their resume selection cleared. The saved content will be deleted.</p>
        {error && <div className="error" role="alert">{error}</div>}
        <div className="footer"><button disabled={busy} onClick={() => setResumeDelete(null)}>Cancel</button>
          <button className="primary" disabled={busy} onClick={deleteResume}>{busy ? 'Deleting…' : 'Delete'}</button></div>
      </div>
    </div>}
  </section>
}
