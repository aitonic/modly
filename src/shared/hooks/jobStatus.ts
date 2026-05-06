export interface RawJobStatus {
  status: 'pending' | 'running' | 'done' | 'error' | 'cancelled'
  progress: number
  step?: string
  output_url?: string
  color_source?: string
  device_used?: string
  texture_has_alpha?: boolean
  alpha_source?: string
  material_alpha_mode?: string
  error?: string
}

export interface JobStatusResult {
  status: 'pending' | 'running' | 'done' | 'error' | 'cancelled'
  progress: number
  step?: string
  outputUrl?: string
  colorSource?: string
  deviceUsed?: string
  textureHasAlpha?: boolean
  alphaSource?: string
  materialAlphaMode?: string
  error?: string
}

export function normalizeJobStatus(data: RawJobStatus): JobStatusResult {
  return {
    ...data,
    outputUrl: data.output_url,
    colorSource: data.color_source,
    deviceUsed: data.device_used,
    textureHasAlpha: data.texture_has_alpha,
    alphaSource: data.alpha_source,
    materialAlphaMode: data.material_alpha_mode,
  }
}
