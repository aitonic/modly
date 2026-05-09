import { readFile, writeFile } from 'node:fs/promises'
import { basename, resolve } from 'node:path'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'

globalThis.self = globalThis
globalThis.createImageBitmap = async () => ({ width: 1, height: 1, close() {} })

function argValue(name) {
  const index = process.argv.indexOf(name)
  return index === -1 ? undefined : process.argv[index + 1]
}

const glbPath = argValue('--glb')
const reportPath = argValue('--report')
if (!glbPath) {
  console.error('Usage: node scripts/three-alpha-glb-smoke.mjs --glb /path/to/model.glb [--report /path/to/report.json]')
  process.exit(2)
}

const bytes = await readFile(resolve(glbPath))
const loader = new GLTFLoader()
const gltf = await new Promise((resolveParse, rejectParse) => {
  const buffer = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength)
  loader.parse(buffer, '', resolveParse, rejectParse)
})

let meshes = 0
let texturedMaterials = 0
let transparentMaterials = 0
let finiteBounds = true
const materialTypes = []

gltf.scene.updateMatrixWorld(true)
gltf.scene.traverse((object) => {
  if (!object.isMesh) return
  meshes += 1
  if (!object.geometry?.attributes?.position) finiteBounds = false
  object.geometry.computeBoundingBox()
  if (!object.geometry.boundingBox || !Number.isFinite(object.geometry.boundingBox.min.x)) finiteBounds = false

  const materials = Array.isArray(object.material) ? object.material : [object.material]
  for (const material of materials) {
    if (!material) continue
    materialTypes.push(material.type)
    if (material.map) texturedMaterials += 1
    if (material.transparent || material.alphaTest > 0) transparentMaterials += 1
  }
})

const result = {
  file: basename(glbPath),
  meshes,
  texturedMaterials,
  transparentMaterials,
  finiteBounds,
  materialTypes,
  nonblankCanvasProxy: meshes > 0 && texturedMaterials > 0 && finiteBounds,
}

const requireTransparent = process.argv.includes('--require-transparent')
const ok = result.nonblankCanvasProxy && (!requireTransparent || transparentMaterials > 0)
if (reportPath) {
  await writeFile(resolve(reportPath), `${JSON.stringify({ ok, ...result }, null, 2)}\n`)
}

console.log(JSON.stringify({ ok, ...result }))
if (!ok) process.exit(1)
