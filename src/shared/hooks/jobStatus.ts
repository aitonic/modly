export interface RawJobStatus {
  status: 'pending' | 'running' | 'done' | 'error' | 'cancelled'
  progress: number
  step?: string
  output_url?: string
  color_source?: string
  device_used?: string
  error?: string
}

export interface JobStatusResult {
  status: 'pending' | 'running' | 'done' | 'error' | 'cancelled'
  progress: number
  step?: string
  outputUrl?: string
  colorSource?: string
  deviceUsed?: string
  error?: string
}

export function normalizeJobStatus(data: RawJobStatus): JobStatusResult {
  return {
    ...data,
    outputUrl: data.output_url,
    colorSource: data.color_source,
    deviceUsed: data.device_used,
  }
}
