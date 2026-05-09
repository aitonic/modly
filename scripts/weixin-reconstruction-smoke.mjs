import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { basename, resolve } from 'node:path'
import { spawnSync } from 'node:child_process'

function argValue(name, fallback) {
  const index = process.argv.indexOf(name)
  return index === -1 ? fallback : process.argv[index + 1]
}

const apiBase = argValue('--api', 'http://127.0.0.1:8765')
const imagePath = resolve(argValue('--image', 'Weixin Image_20260506140030_2512_15.jpg'))
const outDir = resolve(argValue('--out-dir', 'docs/artifacts/weixin-reconstruction-script-smoke'))
const timeoutMs = Number(argValue('--timeout-ms', '1800000'))
const pollMs = Number(argValue('--poll-ms', '5000'))

await mkdir(outDir, { recursive: true })

const imageBytes = await readFile(imagePath)
const form = new FormData()
form.set('image', new Blob([imageBytes], { type: 'image/jpeg' }), basename(imagePath))
form.set('params', JSON.stringify({ reconstruction_candidate_count: 1 }))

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
  console.log(`${status.status} ${status.progress} ${status.step || ''}`)
  if (status.status !== 'pending' && status.status !== 'running') break
  await new Promise((resolveSleep) => setTimeout(resolveSleep, pollMs))
}

if (!status || status.status === 'pending' || status.status === 'running') {
  console.error('Timed out waiting for generation job')
  process.exit(1)
}

if (status.status !== 'done') {
  process.exit(0)
}

const outputUrl = status.output_url
const glbPath = `${outDir}/output.glb`
const glbResponse = await fetch(`${apiBase}${outputUrl}`)
if (!glbResponse.ok) {
  console.error(`Failed to download GLB: ${glbResponse.status}`)
  process.exit(1)
}
await writeFile(glbPath, Buffer.from(await glbResponse.arrayBuffer()))

const visual = spawnSync(
  'npm',
  [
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
  ],
  { stdio: 'inherit' },
)
const alpha = spawnSync(
  'npm',
  ['run', 'smoke:alpha-glb', '--', '--glb', glbPath, '--report', `${outDir}/alpha-glb-smoke.json`],
  { stdio: 'inherit' },
)

if (visual.status !== 0 || alpha.status !== 0) process.exit(1)
if (status.geometry_quality !== 'pass') process.exit(1)
