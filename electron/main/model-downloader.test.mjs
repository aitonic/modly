import test from 'node:test'
import assert from 'node:assert/strict'
import { buildSync } from 'esbuild'
import { createRequire } from 'node:module'
import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'

function loadModule() {
  const testDir = mkdtempSync(join(tmpdir(), 'modly-model-downloader-test-'))
  const outfile = join(testDir, 'model-downloader.cjs')
  const electronStub = join(testDir, 'node_modules', 'electron')
  mkdirSync(electronStub, { recursive: true })
  writeFileSync(join(electronStub, 'index.js'), 'module.exports = { app: { getPath: () => "" }, net: {} }', 'utf8')
  const require = createRequire(import.meta.url)
  const result = buildSync({
    entryPoints: [resolve('electron/main/model-downloader.ts')],
    bundle: true,
    platform: 'node',
    format: 'cjs',
    external: ['electron'],
    write: false,
  })
  writeFileSync(outfile, result.outputFiles[0].text, 'utf8')
  return require(outfile)
}

test('isModelDownloaded requires declared downloadCheck file', () => {
  const mod = loadModule()
  const modelsDir = mkdtempSync(join(tmpdir(), 'modly-models-'))
  mkdirSync(join(modelsDir, 'mac', 'image-to-glb'), { recursive: true })
  writeFileSync(join(modelsDir, 'mac', 'image-to-glb', 'other.bin'), 'x')

  assert.equal(mod.isModelDownloaded(modelsDir, 'mac/image-to-glb', 'model.safetensors'), false)

  writeFileSync(join(modelsDir, 'mac', 'image-to-glb', 'model.safetensors'), 'x')
  assert.equal(mod.isModelDownloaded(modelsDir, 'mac/image-to-glb', 'model.safetensors'), true)
})

test('isModelDownloaded rejects unsafe downloadCheck paths', () => {
  const mod = loadModule()
  const modelsDir = mkdtempSync(join(tmpdir(), 'modly-models-'))
  mkdirSync(join(modelsDir, 'mac', 'image-to-glb'), { recursive: true })
  writeFileSync(join(modelsDir, 'mac', 'model.safetensors'), 'x')
  const outside = join(mkdtempSync(join(tmpdir(), 'modly-outside-')), 'model.safetensors')
  writeFileSync(outside, 'x')

  assert.equal(mod.isModelDownloaded(modelsDir, 'mac/image-to-glb', '../model.safetensors'), false)
  assert.equal(mod.isModelDownloaded(modelsDir, 'mac/image-to-glb', outside), false)
})
