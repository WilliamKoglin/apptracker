import React, { useState } from 'react'

const dayMs = 86400000
const dateKey = d => d.toISOString().slice(0, 10)
const utcDate = (year, month, day) => new Date(Date.UTC(year, month, day))
const displayDay = value => new Date(value + 'T12:00:00Z').toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' })
const series = [
  { key: 'applications', label: 'Applications', color: '#ef7979' },
  { key: 'oa', label: 'OA', color: '#c29aff' },
  { key: 'interview', label: 'Interviews', color: '#79b9ff' },
  { key: 'offer', label: 'Offers', color: '#e8bd58' },
]
const metrics = [['response', 'Response'], ['oa', 'OA'], ['interview', 'Interview'], ['offer', 'Offer']]

function cellColor(count) {
  if (!count) return 'transparent'
  if (count >= 20) return '#d6a82b'
  if (count >= 11) return '#bcc2cb'
  return `rgba(169, 37, 37, ${0.4 + (count - 1) * 0.6 / 9})`
}

function Calendar({ stats }) {
  const currentYear = Number(stats.today.slice(0, 4))
  const [chosenYear, setChosenYear] = useState(null)
  const year = chosenYear ?? currentYear
  const years = [...new Set([currentYear, ...Object.keys(stats.calendar).map(d => Number(d.slice(0, 4)))])].sort((a, b) => b - a)
  const first = utcDate(year, 0, 1)
  const days = Math.round((utcDate(year + 1, 0, 1) - first) / dayMs)
  const cells = Array.from({ length: first.getUTCDay() }, () => null)
  for (let i = 0; i < days; i++) cells.push(new Date(first.getTime() + i * dayMs))
  const months = Array.from({ length: 12 }, (_, m) => {
    const date = utcDate(year, m, 1)
    return { label: date.toLocaleDateString('en-US', { month: 'short', timeZone: 'UTC' }), week: Math.floor((first.getUTCDay() + (date - first) / dayMs) / 7) + 1 }
  })
  return <section className="panel analytics-panel">
    <div className="analytics-head"><div><h2>Application calendar</h2><p className="muted">Daily submissions and consecutive application days.</p></div>
      <select className="yearselect" aria-label="Calendar year" value={year} onChange={e => setChosenYear(Number(e.target.value))}>{years.map(y => <option key={y}>{y}</option>)}</select></div>
    <div className="streaks"><div><span>Current streak</span><strong>{stats.current_streak} days</strong></div>
      <div><span>Longest streak</span><strong>{stats.longest_streak} days</strong></div></div>
    <div className="calendar-scroll"><div className="calendar-layout">
      <div className="daylabels">{['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map(d => <span key={d}>{d}</span>)}</div>
      <div><div className="monthlabels">{months.map(m => <span key={m.label} style={{ gridColumn: m.week }}>{m.label}</span>)}</div>
        <div className="calendar-grid">{cells.map((day, index) => {
          if (!day) return <span className="calendar-pad" key={'pad' + index} />
          const key = dateKey(day), count = stats.calendar[key] || 0
          const label = `${displayDay(key)} · ${count} application${count === 1 ? '' : 's'}`
          return <span className="calendar-cell" key={key} tabIndex="0" aria-label={label} title={label}
            style={{ backgroundColor: cellColor(count) }}><span className="cell-tooltip">{label}</span></span>
        })}</div>
      </div>
    </div></div>
    <div className="calendar-legend">{[[0, '0'], [1, '1'], [5, '5'], [10, '10'], [11, '11–19'], [20, '20+']].map(([n, label]) =>
      <span key={n}><i style={{ backgroundColor: cellColor(n) }} />{label}</span>)}</div>
    <p className="muted">A streak counts consecutive days with at least one application. The current streak may end today or yesterday.</p>
  </section>
}

function Timeline({ timeline }) {
  const [selected, setSelected] = useState(null)
  if (!timeline.length) return <section className="panel analytics-panel"><h2>Application timeline</h2><p className="muted">No activity yet.</p></section>
  const width = 900, height = 330, left = 60, right = 22, top = 20, bottom = 62
  const start = Date.parse(timeline[0].date), end = Date.parse(timeline[timeline.length - 1].date)
  const max = Math.max(1, ...timeline.flatMap(row => series.map(s => row[s.key])))
  const step = Math.max(1, Math.ceil(max / 4)), ceiling = step * 4
  const x = time => start === end ? (left + width - right) / 2 : left + (time - start) / (end - start) * (width - left - right)
  const y = value => height - bottom - value / ceiling * (height - top - bottom)
  const activeIndex = Math.min(selected ?? timeline.length - 1, timeline.length - 1)
  const active = timeline[activeIndex]
  function pointer(e) {
    const rect = e.currentTarget.getBoundingClientRect()
    const px = (e.clientX - rect.left) / rect.width * width
    let nearest = 0
    for (let i = 1; i < timeline.length; i++) {
      if (Math.abs(x(Date.parse(timeline[i].date)) - px) < Math.abs(x(Date.parse(timeline[nearest].date)) - px)) nearest = i
    }
    setSelected(nearest)
  }
  const ticks = Array.from({ length: start === end ? 1 : 5 }, (_, i) => start === end ? start : start + (end - start) * i / 4)
  return <section className="panel analytics-panel">
    <h2>Application timeline</h2><p className="muted">Cumulative counts by date. Milestones use their first recorded status date.</p>
    <div className="chartlegend">{series.map(s => <span key={s.key}><i style={{ background: s.color }} />{s.label}</span>)}</div>
    <svg className="linechart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Cumulative application and milestone counts over time" onPointerMove={pointer}>
      {Array.from({ length: 5 }, (_, i) => <g key={i}><line x1={left} x2={width - right} y1={y(i * step)} y2={y(i * step)} stroke="#393939" />
        <text x={left - 10} y={y(i * step) + 4} textAnchor="end">{i * step}</text></g>)}
      <text x="15" y={(top + height - bottom) / 2} textAnchor="middle" transform={`rotate(-90 15 ${(top + height - bottom) / 2})`}>Count</text>
      {ticks.map((time, i) => <text key={i} x={x(time)} y={height - 33} textAnchor="middle">{new Date(time).toLocaleDateString('en-US', { month: 'short', day: 'numeric', ...(end - start > 31536000000 ? { year: '2-digit' } : {}), timeZone: 'UTC' })}</text>)}
      <text x={(left + width - right) / 2} y={height - 8} textAnchor="middle">Date</text>
      {series.map(s => {
        let path = ''
        timeline.forEach((row, i) => { path += i ? ` H ${x(Date.parse(row.date))} V ${y(row[s.key])}` : `M ${x(Date.parse(row.date))} ${y(row[s.key])}` })
        return <path key={s.key} d={path} stroke={s.color} strokeWidth="3" fill="none" />
      })}
      <line x1={x(Date.parse(active.date))} x2={x(Date.parse(active.date))} y1={top} y2={height - bottom} stroke="#aaa" strokeDasharray="4 4" />
      {series.map(s => <circle key={s.key} cx={x(Date.parse(active.date))} cy={y(active[s.key])} r="4" fill={s.color} />)}
    </svg>
    <div className="chartreadout"><strong>{displayDay(active.date)}</strong>{series.map(s => <span key={s.key}>{s.label} {active[s.key]}</span>)}</div>
    <label className="muted chartslider">Explore dates<input type="range" min="0" max={timeline.length - 1} value={activeIndex} onChange={e => setSelected(Number(e.target.value))} /></label>
    <p className="muted">Applications use the date applied. Imported milestones use the import date unless earlier history was recorded.</p>
  </section>
}

function Funnel({ overall }) {
  const stages = [['Applied', overall.total], ['OA', overall.metrics.oa.count], ['Interview', overall.metrics.interview.count], ['Offer', overall.metrics.offer.count]]
  return <section className="panel analytics-panel"><h2>Application funnel</h2>
    <p className="muted">Recorded milestones across all applications.</p>
    <div className="funnel">{stages.map(([label, count], i) => {
      const previous = i ? stages[i - 1][1] : count
      const loss = previous - count
      return <div className="funnelrow" key={label}>
        <div className="funnellabel"><strong>{label}</strong><span>{count} · {overall.total ? (count / overall.total * 100).toFixed(1) : '0.0'}%</span></div>
        <div className="funneltrack"><div style={{ width: (overall.total ? count / overall.total * 100 : 0) + '%' }} /></div>
        {i > 0 && <small>{loss > 0 ? `${loss} fewer than previous stage` : loss < 0 ? `${-loss} more than previous stage` : 'Same count as previous stage'}</small>}
      </div>
    })}</div>
    <p className="muted">Stages count recorded events independently. Applications can skip a stage.</p>
  </section>
}

function Comparison({ groups }) {
  const versions = groups.filter(g => g.id !== null)
  const [leftId, setLeftId] = useState(null)
  const [rightId, setRightId] = useState(null)
  const left = versions.find(v => v.id === leftId) ?? versions[0]
  const right = versions.find(v => v.id === rightId && v.id !== left?.id) ?? versions.find(v => v.id !== left?.id)
  return <section className="panel analytics-panel"><h2>Resume comparison</h2>
    {versions.length < 2 ? <p className="muted">Add at least two named resume versions to compare them.</p> : <>
      <div className="compareselect"><label>First resume<select value={left.id} onChange={e => setLeftId(Number(e.target.value))}>
        {versions.map(v => <option key={v.id} value={v.id} disabled={v.id === right.id}>{v.name}</option>)}</select></label>
        <label>Second resume<select value={right.id} onChange={e => setRightId(Number(e.target.value))}>
          {versions.map(v => <option key={v.id} value={v.id} disabled={v.id === left.id}>{v.name}</option>)}</select></label></div>
      <div className="tablewrap"><table><thead><tr><th>Metric</th><th>{left.name}</th><th>{right.name}</th></tr></thead>
        <tbody><tr><td>Applications</td><td>{left.total}</td><td>{right.total}</td></tr>
          {metrics.map(([key, label]) => <tr key={key}><td>{label}</td>{[left, right].map(g => <td key={g.id}>
            {(g.metrics[key].rate * 100).toFixed(1)}% <small>{g.metrics[key].count} / {g.total}</small></td>)}</tr>)}</tbody></table></div>
    </>}
  </section>
}

export default function Analytics({ stats }) {
  return <div className="analytics">
    <Calendar stats={stats} />
    <Timeline timeline={stats.timeline} />
    <Funnel overall={stats.overall} />
    <Comparison groups={stats.by_version} />
  </div>
}
