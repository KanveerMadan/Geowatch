// NOAA fractional-year approximation. Geographic coordinates in degrees east/north.
export function subsolar(date = new Date()) {
  const hours = date.getUTCHours() + date.getUTCMinutes() / 60 + date.getUTCSeconds() / 3600
  const day = Math.floor((date - Date.UTC(date.getUTCFullYear(), 0, 1)) / 86400000)
  const yearDays = (Date.UTC(date.getUTCFullYear() + 1, 0, 1) - Date.UTC(date.getUTCFullYear(), 0, 1)) / 86400000
  const g = 2 * Math.PI / yearDays * (day + (hours - 12) / 24)
  const eq = 229.18 * (.000075 + .001868 * Math.cos(g) - .032077 * Math.sin(g) - .014615 * Math.cos(2*g) - .040849 * Math.sin(2*g))
  const dec = .006918 - .399912*Math.cos(g) + .070257*Math.sin(g) - .006758*Math.cos(2*g) + .000907*Math.sin(2*g) - .002697*Math.cos(3*g) + .00148*Math.sin(3*g)
  return { lat: dec * 180 / Math.PI, lon: ((180 - hours * 15 - eq / 4 + 540) % 360) - 180 }
}
