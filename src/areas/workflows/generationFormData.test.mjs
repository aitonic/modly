import test from 'node:test'
import assert from 'node:assert/strict'
import { buildSync } from 'esbuild'
import { createRequire } from 'node:module'
import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'

function loadModule() {
  const outfile = join(mkdtempSync(join(tmpdir(), 'modly-workflow-form-test-')), 'generationFormData.cjs')
  const require = createRequire(import.meta.url)
  const result = buildSync({
    entryPoints: [resolve('src/areas/workflows/generationFormData.ts')],
    bundle: true,
    platform: 'node',
    format: 'cjs',
    write: false,
  })
  writeFileSync(outfile, result.outputFiles[0].text, 'utf8')
  return require(outfile)
}

test('workflow generation form keeps legacy single-image payload', async () => {
  const mod = loadModule()
  const fd = mod.buildWorkflowGenerationFormData({
    image: { blob: new Blob(['a'], { type: 'image/png' }), filename: 'pet.png' },
    modelId: 'model-a',
    params: { quality: 1 },
  })

  assert.deepEqual(Array.from(fd.keys()), [
    'image',
    'model_id',
    'collection',
    'remesh',
    'enable_texture',
    'texture_resolution',
    'params',
  ])
  assert.equal(fd.get('model_id'), 'model-a')
  assert.equal(fd.get('collection'), 'Workflows')
  assert.equal(JSON.parse(fd.get('params')).quality, 1)
})

test('workflow generation form maps future multi-view payload to images and labels', () => {
  const mod = loadModule()
  const fd = mod.buildWorkflowGenerationFormData({
    sourceViews: [
      { blob: new Blob(['a'], { type: 'image/png' }), filename: 'front.png', label: 'front' },
      { blob: new Blob(['b'], { type: 'image/png' }), filename: 'left.png', label: 'left' },
    ],
    modelId: 'model-a',
    params: {},
  })

  assert.equal(fd.getAll('images').length, 2)
  assert.deepEqual(JSON.parse(fd.get('view_labels')), ['front', 'left'])
  assert.equal(fd.has('image'), false)
})

test('workflow generation form rejects mixed image and images payloads', () => {
  const mod = loadModule()

  assert.throws(() => mod.buildWorkflowGenerationFormData({
    image: { blob: new Blob(['a'], { type: 'image/png' }), filename: 'pet.png' },
    sourceViews: [
      { blob: new Blob(['b'], { type: 'image/png' }), filename: 'front.png' },
      { blob: new Blob(['c'], { type: 'image/png' }), filename: 'left.png' },
    ],
    modelId: 'model-a',
    params: {},
  }), /cannot mix image and images/)
})
