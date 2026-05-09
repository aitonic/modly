export interface RawJobStatus {
  status: 'pending' | 'running' | 'done' | 'error' | 'cancelled'
  progress: number
  step?: string
  output_url?: string
  color_source?: string
  device_used?: string
  geometry_mode?: string
  texture_has_alpha?: boolean
  alpha_source?: string
  material_alpha_mode?: string
  input_mode?: 'single_image' | 'multi_view'
  source_view_count?: number
  accepted_source_view_count?: number
  source_views?: Array<Record<string, unknown>>
  view_coverage_quality?: string
  view_coverage_errors?: string[]
  reconstruction_method?: string
  multi_view_strategy?: string
  error?: string
}

export interface JobStatusResult {
  status: 'pending' | 'running' | 'done' | 'error' | 'cancelled'
  progress: number
  step?: string
  outputUrl?: string
  colorSource?: string
  deviceUsed?: string
  geometryMode?: string
  textureHasAlpha?: boolean
  alphaSource?: string
  materialAlphaMode?: string
  inputMode?: 'single_image' | 'multi_view'
  sourceViewCount?: number
  acceptedSourceViewCount?: number
  sourceViews?: Array<Record<string, unknown>>
  viewCoverageQuality?: string
  viewCoverageErrors?: string[]
  reconstructionMethod?: string
  multiViewStrategy?: string
  error?: string
}

export function normalizeJobStatus(data: RawJobStatus): JobStatusResult {
  return {
    ...data,
    outputUrl: data.output_url,
    colorSource: data.color_source,
    deviceUsed: data.device_used,
    geometryMode: data.geometry_mode,
    textureHasAlpha: data.texture_has_alpha,
    alphaSource: data.alpha_source,
    materialAlphaMode: data.material_alpha_mode,
    inputMode: data.input_mode,
    sourceViewCount: data.source_view_count,
    acceptedSourceViewCount: data.accepted_source_view_count,
    sourceViews: data.source_views,
    viewCoverageQuality: data.view_coverage_quality,
    viewCoverageErrors: data.view_coverage_errors,
    reconstructionMethod: data.reconstruction_method,
    multiViewStrategy: data.multi_view_strategy,
  }
}
