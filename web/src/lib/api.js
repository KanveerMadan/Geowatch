/*
 * The GeoWatch API. VITE_* values are inlined into the bundle, so the key is
 * a development shared secret for a localhost tool, not client
 * authentication (the same caveat as C40 and the old UI's api.js).
 */
export const API_BASE = import.meta.env.VITE_API_BASE ?? (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')
const KEY = import.meta.env.DEV ? import.meta.env.VITE_GEOWATCH_API_KEY : undefined

// Fixed 2026-10-29: how often a running job is asked for news.
export const JOB_POLL_MS = 1500
// The first request can wake a sleeping free Render service.
const REQUEST_TIMEOUT_MS = 90000

export class ApiError extends Error {
  constructor(status, detail) {
    super(`HTTP ${status}`)
    this.status = status
    this.detail = detail // kept for the details view; the UI never prints it raw
  }
}

async function request(path, { method = 'GET', body, signal, timeoutMs = REQUEST_TIMEOUT_MS } = {}) {
  const timeout = AbortSignal.timeout(timeoutMs)
  const r = await fetch(`${API_BASE}${path}`, {
    method,
    headers: { ...(KEY ? { 'X-API-Key': KEY } : {}), ...(body ? { 'Content-Type': 'application/json' } : {}) },
    body: body ? JSON.stringify(body) : undefined,
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  })
  if (!r.ok) {
    let detail = null
    try { detail = (await r.json()).detail } catch { /* not JSON */ }
    throw new ApiError(r.status, detail)
  }
  return r
}

const call = async (path, opts) => (await request(path, opts)).json()

export const getLimits = () => call('/')

/** Start a sleeping free API while the explorer itself is still loading. */
export const wakeApi = () => request('/health').catch(() => null)

/** `boundaryId`: an ingested ward layer covering the area, so the result
 *  carries ward units for the Flood tab's ranking. */
export const startJob = ([west, south, east, north], label, boundaryId = null) =>
  call('/api/jobs', { method: 'POST', body: { west, south, east, north, aoi_label: label,
    ...(boundaryId ? { boundary_layer_id: boundaryId } : {}) } })

export const getJob = (id, signal) => call(`/api/jobs/${id}`, { signal })
export const cancelJob = (id) => call(`/api/jobs/${id}`, { method: 'DELETE' })

export const getFeatures = (resultId, unitType, signal) =>
  call(`/api/results/${resultId}/features/${unitType}`, { signal })

export const getBuildings = (resultId) => call(`/api/results/${resultId}/buildings`)

export const getResult = (resultId, signal) => call(`/api/results/${resultId}`, { signal })

export const getChangeFeatures = (resultId, signal) =>
  call(`/api/results/${resultId}/change/features`, { signal })

export const getImageryYears = (resultId, signal) => call(`/api/imagery/${resultId}`, { signal })

// First requests run Earth Engine: allow far longer than a plain read.
const IMAGERY_TIMEOUT_MS = 240000

/** One year's picture as an object URL. The caller revokes it. */
export async function getImageryYear(resultId, year, signal) {
  const r = await request(`/api/imagery/${resultId}/${year}`, { signal, timeoutMs: IMAGERY_TIMEOUT_MS })
  return URL.createObjectURL(await r.blob())
}

export const getBoundaries = () => call('/api/boundaries')

export const getWard = (resultId, unitType, unitId) =>
  call(`/api/results/${resultId}/wards/${unitType}/${encodeURIComponent(unitId)}`)

/** A label the API's whitelist accepts, from a place name. */
export function aoiLabel(name) {
  const s = String(name ?? 'area').toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '').slice(0, 40)
  return s || 'area'
}

export const getChangeCell = (resultId, unitIndex, signal, query) =>
  call(`/api/results/${resultId}/change/cells/${encodeURIComponent(unitIndex)}${query ? '?' + new URLSearchParams(query) : ''}`, { signal })

export const compareChange = (resultId, query, signal) =>
  call(`/api/results/${resultId}/change/compare?${new URLSearchParams(query)}`, { signal })

export const getChangeZone = (resultId, type, id, signal) =>
  call(`/api/results/${resultId}/change/summary/${encodeURIComponent(type)}/${encodeURIComponent(id)}`, { signal })

export const getUnitPage = (resultId, type, offset, limit, signal) =>
  call(`/api/results/${resultId}/wards/${encodeURIComponent(type)}?offset=${offset}&limit=${limit}`, { signal })

export const getAnnualChange = (id, years, signal) =>
  call(`/api/imagery/${id}/${years[1]}?compare_from=${years[0]}`, { signal, timeoutMs: IMAGERY_TIMEOUT_MS })
