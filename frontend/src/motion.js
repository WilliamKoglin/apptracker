import { flushSync } from 'react-dom'

let activeTransition

export function animateNavigation(axis, direction, update, destination) {
  const root = document.documentElement
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (!document.startViewTransition || reduced) {
    flushSync(update)
    const duration = axis === 'horizontal' && destination === 'home' ? 420 : 840
    return reduced ? Promise.resolve() : new Promise(resolve => window.setTimeout(resolve, duration))
  }
  activeTransition?.skipTransition()
  root.dataset.motion = axis
  root.dataset.direction = direction
  if (destination) root.dataset.destination = destination
  else delete root.dataset.destination
  const transition = document.startViewTransition(() => flushSync(update))
  activeTransition = transition
  return transition.finished.catch(() => {}).finally(() => {
    if (activeTransition === transition) {
      delete root.dataset.motion
      delete root.dataset.direction
      delete root.dataset.destination
      activeTransition = null
    }
  })
}
