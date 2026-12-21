import React, { useEffect, useLayoutEffect, useRef, useState } from 'react'

const colors = {
  Red: ['#a92525', '#ffffff'],
  Orange: ['#c45c16', '#ffffff'],
  Yellow: ['#f3de72', '#171717'],
  Green: ['#36985e', '#101010'],
  Blue: ['#2765c5', '#ffffff'],
  Indigo: ['#5144b5', '#ffffff'],
  Violet: ['#873caf', '#ffffff'],
}

function preference(key, fallback, valid) {
  try {
    const value = localStorage.getItem(key)
    return valid(value) ? value : fallback
  } catch { return fallback }
}

function ThemeIcon({ sun }) {
  return sun ? <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
    <circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M19 5l-1.5 1.5m-11 11L5 19" />
  </svg> : <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
    <path d="M20.5 15.3A8.5 8.5 0 0 1 8.7 3.5a8.5 8.5 0 1 0 11.8 11.8Z" />
  </svg>
}

export default function ThemePicker() {
  const [mode, setMode] = useState(() => preference('tracker-mode', 'dark', v => v === 'dark' || v === 'light'))
  const [color, setColor] = useState(() => preference('tracker-color', 'Red', v => Object.hasOwn(colors, v)))
  const [open, setOpen] = useState(false)
  const picker = useRef(null)
  const trigger = useRef(null)
  useEffect(() => {
    if (!open) return
    function outside(e) {
      if (!picker.current?.contains(e.target)) setOpen(false)
    }
    function escape(e) {
      if (e.key === 'Escape') { setOpen(false); trigger.current?.focus() }
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [open])
  useLayoutEffect(() => {
    const root = document.documentElement
    root.dataset.mode = mode
    root.style.setProperty('--accent', colors[color][0])
    root.style.setProperty('--accent-ink', colors[color][1])
    try {
      localStorage.setItem('tracker-mode', mode)
      localStorage.setItem('tracker-color', color)
    } catch { /* Preferences still work for this session. */ }
  }, [mode, color])

  return <div className="theme-picker">
    <button className="theme-toggle" onClick={() => setMode(mode === 'dark' ? 'light' : 'dark')}
      aria-label={mode === 'dark' ? 'Switch to day mode' : 'Switch to night mode'}
      title={mode === 'dark' ? 'Switch to day mode' : 'Switch to night mode'}><ThemeIcon sun={mode === 'dark'} /></button>
    <div className="swatch-picker" ref={picker}>
      <button ref={trigger} className="swatch-trigger" aria-label={`Secondary color, ${color}`}
        aria-expanded={open} aria-controls="color-swatches" onClick={() => setOpen(!open)}>
        <span className="color-cell" style={{ background: colors[color][0] }} />
        <svg viewBox="0 0 12 8" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="m1 1 5 5 5-5" /></svg>
      </button>
      {open && <div id="color-swatches" className="swatch-menu" role="group" aria-label="Secondary colors">
        {Object.entries(colors).map(([name, [hex, ink]]) => <button key={name} className="swatch-option"
          aria-label={name} title={name} aria-pressed={color === name}
          onClick={() => { setColor(name); setOpen(false); trigger.current?.focus() }}>
          <span className="swatch-chip" style={{ background: hex, color: ink }}>
            {color === name && <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="m3 8 3 3 7-7" /></svg>}
          </span>
        </button>)}
      </div>}
    </div>
  </div>
}
