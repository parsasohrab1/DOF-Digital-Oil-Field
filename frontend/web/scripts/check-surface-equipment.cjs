// Run from frontend/web: node scripts/check-surface-equipment.cjs
const assert = require('node:assert/strict')
const { buildSync } = require('esbuild')
const path = require('node:path')
const entry = path.resolve(__dirname, '../src/components/SurfaceEquipment.tsx')
const { outputFiles } = buildSync({ entryPoints: [entry], bundle: true, platform: 'node',
  format: 'cjs', packages: 'external', loader: { '.css': 'empty' }, jsx: 'automatic', write: false })
const compiled = { exports: {} }
new Function('require', 'module', 'exports', outputFiles[0].text)(require, compiled, compiled.exports)
const { makeParts } = compiled.exports
const demo = {
  surfaceData: { wellheadPressure: 0, wellheadTemperature: 75, flowRate: 900 },
  wellheadEquipment: { masterValve: { status: 'closed', position: 0 }, pressureGauges: [{name:'THP',value:0,unit:'psi'}] },
  bop: {type:'stack',pressureRating:10000,stackHeight:3.5,status:'maintenance'}
}
for (const mode of ['production','drilling']) {
  const parts = makeParts(demo, mode)
  assert.equal(new Set(parts.map(p=>p.id)).size,parts.length)
  assert.ok(parts.every(p=>p.metrics.length>0 && p.name && p.english))
}
const prod = Object.fromEntries(makeParts(demo,'production').map(p=>[p.id,p]))
const drilling = Object.fromEntries(makeParts(demo,'drilling').map(p=>[p.id,p]))
assert.equal(prod.master.metrics[1][1], '0')
assert.equal(prod.base.metrics[0][1], '0')
assert.equal(prod.gauge.metrics[0][1], '0')
assert.equal(prod.wing.metrics[0][1], '—')
assert.equal(drilling.stack.metrics[1][1], '10,000')
assert.equal(drilling['pipe-ram'].metrics[0][1], 'داده موجود نیست')
assert.ok(!prod.annular && !drilling.master)
assert.equal(makeParts({},'production').find(p=>p.id==='meter').metrics[0][1], '—')
console.log('Surface equipment: 12 assertions passed; mode separation, zero values and missing-data handling verified.')
