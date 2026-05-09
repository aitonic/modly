import test from 'node:test'
import assert from 'node:assert/strict'
import { buildSync } from 'esbuild'
import { createRequire } from 'node:module'
import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'

function loadModule() {
  const outfile = join(mkdtempSync(join(tmpdir(), 'modly-job-status-test-')), 'jobStatus.cjs')
  const require = createRequire(import.meta.url)
  const result = buildSync({
    entryPoints: [resolve('src/shared/hooks/jobStatus.ts')],
    bundle: true,
    platform: 'node',
    format: 'cjs',
    write: false,
  })
  writeFileSync(outfile, result.outputFiles[0].text, 'utf8')
  return require(outfile)
}

test('normalizeJobStatus maps backend color and device fields for the app store', () => {
  const mod = loadModule()

  const result = mod.normalizeJobStatus({
    status: 'done',
    progress: 100,
    output_url: '/workspace/out.glb',
    color_source: 'vertex_color',
    device_used: 'mps',
    geometry_mode: 'complete_cutout',
    texture_has_alpha: true,
    alpha_source: 'matting',
    material_alpha_mode: 'BLEND',
  })

  assert.equal(result.outputUrl, '/workspace/out.glb')
  assert.equal(result.colorSource, 'vertex_color')
  assert.equal(result.deviceUsed, 'mps')
  assert.equal(result.geometryMode, 'complete_cutout')
  assert.equal(result.textureHasAlpha, true)
  assert.equal(result.alphaSource, 'matting')
  assert.equal(result.materialAlphaMode, 'BLEND')
})

test('normalizeJobStatus maps multi-view fields', () => {
  const mod = loadModule()

  const result = mod.normalizeJobStatus({
    status: 'error',
    progress: 100,
    input_mode: 'multi_view',
    source_view_count: 2,
    accepted_source_view_count: 1,
    source_views: [{ index: 0, accepted: true }],
    view_coverage_quality: 'fail',
    view_coverage_errors: ['duplicate view'],
    reconstruction_method: 'multi_view_reconstruction',
    multi_view_strategy: 'candidate_selection',
  })

  assert.equal(result.inputMode, 'multi_view')
  assert.equal(result.sourceViewCount, 2)
  assert.equal(result.acceptedSourceViewCount, 1)
  assert.equal(result.sourceViews[0].index, 0)
  assert.equal(result.viewCoverageQuality, 'fail')
  assert.deepEqual(result.viewCoverageErrors, ['duplicate view'])
  assert.equal(result.reconstructionMethod, 'multi_view_reconstruction')
  assert.equal(result.multiViewStrategy, 'candidate_selection')
})
