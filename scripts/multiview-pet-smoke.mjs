import { copyFile, mkdir, readFile, readdir, writeFile } from 'node:fs/promises'
import { existsSync } from 'node:fs'
import { basename, extname, resolve } from 'node:path'
import { spawnSync } from 'node:child_process'

function argValue(name, fallback) {
  const index = process.argv.indexOf(name)
  return index === -1 ? fallback : process.argv[index + 1]
}

function hasArg(name) {
  return process.argv.includes(name)
}

async function readLabels(labelsPath, files) {
  if (!labelsPath) return files.map(() => null)
  const parsed = JSON.parse(await readFile(resolve(labelsPath), 'utf8'))
  if (Array.isArray(parsed)) return parsed.map((item) => item || null)
  return files.map((file) => parsed[basename(file)] ?? null)
}

async function writeViewer({ outDir, apiBase, outputUrl }) {
  const threeUrl = `file://${resolve('node_modules/three/build/three.module.js')}`
  const addonsUrl = `file://${resolve('node_modules/three/examples/jsm/')}/`
  const html = `<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Modly multi-view smoke</title>
  <style>
    html, body { margin: 0; width: 100%; height: 100%; background: #111; overflow: hidden; }
    canvas { display: block; width: 100vw; height: 100vh; }
  </style>
  <script type="importmap">
    {"imports":{"three":"${threeUrl}","three/addons/":"${addonsUrl}"}}
  </script>
</head>
<body>
  <script type="module">
    import * as THREE from 'three';
    import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    document.body.appendChild(renderer.domElement);
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x111111);
    const camera = new THREE.PerspectiveCamera(40, window.innerWidth / window.innerHeight, 0.01, 100);
    camera.position.set(0.9, 0.7, 1.8);
    scene.add(new THREE.HemisphereLight(0xffffff, 0x333333, 2.0));
    const light = new THREE.DirectionalLight(0xffffff, 2.5);
    light.position.set(2, 3, 4);
    scene.add(light);
    const loader = new GLTFLoader();
    loader.load('${apiBase}${outputUrl}', (gltf) => {
      scene.add(gltf.scene);
      const box = new THREE.Box3().setFromObject(gltf.scene);
      const center = box.getCenter(new THREE.Vector3());
      const size = box.getSize(new THREE.Vector3()).length() || 1;
      gltf.scene.position.sub(center);
      camera.position.set(size * 0.45, size * 0.35, size * 1.05);
      camera.lookAt(0, 0, 0);
      renderer.render(scene, camera);
      window.__MODLY_READY__ = true;
    }, undefined, (err) => {
      document.body.textContent = String(err);
      window.__MODLY_READY__ = false;
    });
  </script>
</body>
</html>
`
  const viewerPath = `${outDir}/browser-viewer.html`
  await writeFile(viewerPath, html)
  return viewerPath
}

function captureChromeScreenshot(viewerPath, screenshotPath) {
  const chrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
  return spawnSync(chrome, [
    '--headless=new',
    '--use-angle=metal',
    '--allow-file-access-from-files',
    '--run-all-compositor-stages-before-draw',
    '--virtual-time-budget=10000',
    '--window-size=1200,900',
    `--screenshot=${screenshotPath}`,
    `file://${viewerPath}`,
  ], { stdio: 'inherit' })
}

function assertScreenshotHasModel(screenshotPath) {
  const python = existsSync('api/.venv/bin/python') ? 'api/.venv/bin/python' : 'python3'
  const check = spawnSync(python, [
    '-c',
    `from PIL import Image
import numpy as np
import sys
path = sys.argv[1]
image = Image.open(path).convert("RGB")
pixels = np.asarray(image, dtype=np.uint8)
background = np.array([17, 17, 17], dtype=np.int16)
delta = np.abs(pixels.astype(np.int16) - background).max(axis=2)
changed = float((delta > 8).mean())
if changed < 0.01:
    raise SystemExit(f"screenshot contains only the viewer background: changed_pixel_ratio={changed:.6f}")
print(f"screenshot changed_pixel_ratio={changed:.6f}")`,
    screenshotPath,
  ], { stdio: 'inherit' })
  return check.status === 0
}

const apiBase = argValue('--api', 'http://127.0.0.1:8765')
const fixtureDir = resolve(argValue('--fixture-dir', 'docs/fixtures/multiview-weixin'))
const labelsPath = argValue('--labels', undefined)
const outDir = resolve(argValue('--out-dir', 'docs/artifacts/multiview-pet-smoke'))
const timeoutMs = Number(argValue('--timeout-ms', '1800000'))
const pollMs = Number(argValue('--poll-ms', '5000'))

await mkdir(outDir, { recursive: true })
await mkdir(`${outDir}/source-views`, { recursive: true })

const files = (await readdir(fixtureDir))
  .filter((name) => ['.jpg', '.jpeg', '.png', '.webp'].includes(extname(name).toLowerCase()))
  .sort()
  .map((name) => resolve(fixtureDir, name))

if (files.length < 2 || files.length > 6) {
  console.error(`Fixture directory must contain 2-6 images; found ${files.length}`)
  process.exit(2)
}

const labels = await readLabels(labelsPath, files)
if (labels.length !== files.length) {
  console.error('Label count must match fixture image count')
  process.exit(2)
}

const form = new FormData()
for (let index = 0; index < files.length; index += 1) {
  const file = files[index]
  await copyFile(file, `${outDir}/source-views/${String(index).padStart(2, '0')}-${basename(file)}`)
  const bytes = await readFile(file)
  const type = extname(file).toLowerCase() === '.png' ? 'image/png' : 'image/jpeg'
  form.append('images', new Blob([bytes], { type }), basename(file))
}
form.append('view_labels', JSON.stringify(labels))

const submitResponse = await fetch(`${apiBase}/generate/from-image`, { method: 'POST', body: form })
const submitText = await submitResponse.text()
await writeFile(`${outDir}/submit.json`, `${submitText}\n`)
if (!submitResponse.ok) {
  console.error(submitText)
  process.exit(1)
}

const submit = JSON.parse(submitText)
const deadline = Date.now() + timeoutMs
let status
while (Date.now() < deadline) {
  const response = await fetch(`${apiBase}/generate/status/${submit.job_id}`)
  const text = await response.text()
  await writeFile(`${outDir}/status.json`, `${text}\n`)
  status = JSON.parse(text)
  await writeFile(`${outDir}/view-coverage.json`, `${JSON.stringify({
    quality: status.view_coverage_quality,
    errors: status.view_coverage_errors ?? [],
    metrics: status.geometry_validation?.view_coverage ?? {},
    source_views: status.source_views ?? [],
  }, null, 2)}\n`)
  console.log(`${status.status} ${status.progress} ${status.step || ''}`)
  if (status.status !== 'pending' && status.status !== 'running') break
  await new Promise((resolveSleep) => setTimeout(resolveSleep, pollMs))
}

if (!status || status.status === 'pending' || status.status === 'running') {
  console.error('Timed out waiting for multi-view generation job')
  process.exit(1)
}

if (status.status !== 'done') {
  console.error(status.error ?? 'multi-view smoke ended without accepted output')
  process.exit(1)
}

const outputUrl = status.output_url
const glbPath = `${outDir}/output.glb`
const glbResponse = await fetch(`${apiBase}${outputUrl}`)
if (!glbResponse.ok) {
  console.error(`Failed to download GLB: ${glbResponse.status}`)
  process.exit(1)
}
await writeFile(glbPath, Buffer.from(await glbResponse.arrayBuffer()))

const visual = spawnSync('npm', [
  'run',
  'smoke:visual-glb',
  '--',
  glbPath,
  '--geometry-mode',
  'reconstruction',
  '--metrics-json',
  `${outDir}/visual-smoke.json`,
  '--evidence-dir',
  `${outDir}/visual-renders`,
], { stdio: 'inherit' })

const glb = spawnSync('npm', [
  'run',
  'smoke:alpha-glb',
  '--',
  '--glb',
  glbPath,
  '--report',
  `${outDir}/alpha-glb-smoke.json`,
], { stdio: 'inherit' })

const viewerPath = await writeViewer({ outDir, apiBase, outputUrl })
if (!hasArg('--no-browser-screenshot')) {
  const screenshotPath = `${outDir}/browser.png`
  const screenshot = captureChromeScreenshot(viewerPath, screenshotPath)
  if (screenshot.status !== 0) process.exit(1)
  if (!assertScreenshotHasModel(screenshotPath)) process.exit(1)
}

const textureEvidence = status.geometry_validation?.multi_view_texture_evidence ?? {}
if (visual.status !== 0 || glb.status !== 0) process.exit(1)
if (status.geometry_quality !== 'pass') process.exit(1)
if (Number(textureEvidence.texture_filled_coverage ?? 1) > 0.70) process.exit(1)
if (Number(textureEvidence.texture_observed_coverage ?? 0) <= 0) process.exit(1)
