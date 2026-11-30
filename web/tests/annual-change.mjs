import test from 'node:test'
import assert from 'node:assert/strict'
import { parseLink, linkQuery, reportHref, yearPair } from '../src/lib/link.js'
import { transitionIndex, csv } from '../src/lib/annualChange.js'

test('change years round-trip beside existing area, job and report parameters', () => {
  const jobId = 'j' + 'a'.repeat(24), years = [2017, 2025], bbox = [75,27,76,28]
  const search = linkQuery({ bbox, jobId, years, tab:'change' })
  assert.deepEqual(parseLink(search), { bbox, jobId, years, tab:'change' })
  assert.deepEqual(yearPair(reportHref('r'+'b'.repeat(24), 'Dwarka', years)), years)
  for (const s of ['from=2016&to=2016','from=2020&to=2019','from=2015&to=2021','to=2020','from=&to=2025']) assert.equal(yearPair(s),null)
})

test('clear transitions have the specified legend classes', () => {
  for (const [a,b,k] of [[1,2,0],[3,4,1],[2,0,2],[0,3,3],[4,1,4],[5,3,5],[3,5,5],[1,1,-1],[6,7,6]]) assert.equal(transitionIndex(a,b),k)
})
test('CSV suppresses unclear change and names the footprint survey years', () => {
  const text = csv({ years:[2021,2026], building_years:[2021,2023], rows:[{key:'foot',label:'Footprints',unit:'km²',
    values:[1,1.001],widths:[.1,.1],clear:false,delta:.001,spread:.2,percent:.1,confidence:'Medium',reason:'Satellite estimates'}] })
  assert.match(text, /"2021","2023"/)
  assert.match(text, /"No clear change"/)
  assert.ok(!text.includes('"0.001"'))
})
