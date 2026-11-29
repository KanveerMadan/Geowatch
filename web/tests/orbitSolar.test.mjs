import { test } from 'node:test'
import assert from 'node:assert/strict'
import { subsolar } from '../src/landing/solar.js'

test('solar declination follows the solstices and equinox', () => {
  for (const [day, expected] of [['2026-06-21', 23.44], ['2026-12-21', -23.44], ['2026-03-20', 0]]) {
    const {lat} = subsolar(new Date(day+'T12:00:00Z'))
    assert.ok(Math.abs(lat - expected) < 1)
  }
})

test('noon moves west by about 15 degrees per UTC hour and wraps at the dateline', () => {
  const noon = subsolar(new Date('2026-11-29T12:00:00Z'))
  const next = subsolar(new Date('2026-11-29T13:00:00Z'))
  assert.ok(Math.abs(noon.lon) < 5)
  assert.ok(Math.abs((noon.lon - next.lon) - 15) < .1)
  const midnight = subsolar(new Date('2024-02-29T00:00:00Z'))
  assert.ok(Math.abs(midnight.lon) > 170 && Math.abs(midnight.lon) <= 180)
})
