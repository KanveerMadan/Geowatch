// The final flight fades through the same sky colour on the first explorer frame.
export function finishFlight() {
  try {
    const at = Number(sessionStorage.getItem('orbit-handoff'))
    sessionStorage.removeItem('orbit-handoff')
    if (at && Date.now() - at < 8000) {
      const haze = document.createElement('div')
      haze.style.cssText = 'position:fixed;inset:0;background:#101820;pointer-events:none;z-index:9999'
      document.body.append(haze)
      const duration = matchMedia('(prefers-reduced-motion: reduce)').matches ? 160 : 650
      const fade = () => haze.animate([{ opacity: 1 }, { opacity: 0 }], { duration, fill: 'forwards' }).finished.then(() => haze.remove())
      const observer = new MutationObserver(() => {
        if (document.querySelector('.app')) { observer.disconnect(); fade() }
      })
      if (document.querySelector('.app')) fade()
      else observer.observe(document.getElementById('root'), { childList: true, subtree: true })
      setTimeout(() => { observer.disconnect(); haze.remove() }, 3000)
    }
  } catch { /* Direct entry and browsers with storage disabled use the normal explorer. */ }
}
