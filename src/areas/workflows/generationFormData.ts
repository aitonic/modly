export interface WorkflowImagePart {
  blob: Blob
  filename: string
}

export interface WorkflowSourceViewPart extends WorkflowImagePart {
  label?: string | null
}

interface WorkflowGenerationFormInput {
  image?: WorkflowImagePart
  sourceViews?: WorkflowSourceViewPart[]
  modelId: string
  params: Record<string, unknown>
}

export function buildWorkflowGenerationFormData(input: WorkflowGenerationFormInput): FormData {
  const sourceViews = input.sourceViews ?? []
  if (input.image && sourceViews.length > 0) {
    throw new Error('Workflow generation cannot mix image and images[] inputs')
  }
  if (!input.image && sourceViews.length === 0) {
    throw new Error('Workflow generation needs an image input')
  }

  const fd = new FormData()
  if (sourceViews.length > 0) {
    if (sourceViews.length < 2 || sourceViews.length > 6) {
      throw new Error('Workflow multi-view generation needs 2-6 source views')
    }
    const labels: Array<string | null> = []
    for (const view of sourceViews) {
      fd.append('images', view.blob, view.filename)
      labels.push(view.label ?? null)
    }
    fd.append('view_labels', JSON.stringify(labels))
  } else if (input.image) {
    fd.append('image', input.image.blob, input.image.filename)
  }

  fd.append('model_id', input.modelId)
  fd.append('collection', 'Workflows')
  fd.append('remesh', 'none')
  fd.append('enable_texture', 'false')
  fd.append('texture_resolution', '1024')
  fd.append('params', JSON.stringify(input.params))
  return fd
}
