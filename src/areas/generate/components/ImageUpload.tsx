import { useState, useCallback } from 'react'
import type { SourceViewInput } from '@shared/stores/appStore'
import { useAppStore } from '@shared/stores/appStore'
import { useGeneration } from '@shared/hooks/useGeneration'

const VIEW_LABELS: Array<NonNullable<SourceViewInput['label']>> = ['front', 'left', 'right', 'back', 'three_quarter']

export default function ImageUpload(): JSX.Element {
  const { currentJob } = useGeneration()
  const { setSelectedImagePath, selectedImagePreviewUrl, setSelectedImagePreviewUrl, setSelectedImageData, selectedSourceViews, setSelectedSourceViews } = useAppStore()
  const [isDragging, setIsDragging] = useState(false)

  const isGenerating = currentJob?.status === 'uploading' || currentJob?.status === 'generating'

  const handleFileSelect = useCallback(async () => {
    const paths = await window.electron.fs.selectImages()
    if (paths.length === 0) return
    if (paths.length >= 2) {
      const views = await Promise.all(paths.slice(0, 6).map(async (path, index) => {
        const base64 = await window.electron.fs.readFileBase64(path)
        const byteArray = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0))
        const blob = new Blob([byteArray], { type: 'image/png' })
        return {
          id: crypto.randomUUID(),
          path,
          previewUrl: URL.createObjectURL(blob),
          data: base64,
          label: VIEW_LABELS[index] ?? undefined,
        }
      }))
      setSelectedSourceViews(views)
      setSelectedImageData(null)
      setSelectedImagePath(views[0].path)
      setSelectedImagePreviewUrl(views[0].previewUrl)
      return
    }
    const path = paths[0]
    setSelectedImageData(null)
    setSelectedSourceViews([])
    setSelectedImagePath(path)

    // Read via IPC → blob URL (file:// blocked when served from localhost in dev)
    const base64 = await window.electron.fs.readFileBase64(path)
    const byteArray = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0))
    const blob = new Blob([byteArray], { type: 'image/png' })
    setSelectedImagePreviewUrl(URL.createObjectURL(blob))
  }, [setSelectedImagePath, setSelectedImagePreviewUrl, setSelectedImageData, setSelectedSourceViews])

  const sourceViewFromFile = useCallback((file: File, index: number): Promise<SourceViewInput> => (
    new Promise((resolve) => {
      const reader = new FileReader()
      reader.onload = (ev) => {
        const dataUrl = ev.target?.result as string
        const base64 = dataUrl.split(',')[1]
        resolve({
          id: crypto.randomUUID(),
          path: (file as File & { path?: string }).path ?? `source-view-${index}.png`,
          previewUrl: URL.createObjectURL(file),
          data: base64,
          label: VIEW_LABELS[index] ?? undefined,
        })
      }
      reader.readAsDataURL(file)
    })
  ), [])

  const handleDrop = useCallback(async (e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(false)
    const dropped = Array.from(e.dataTransfer.files).filter((file) => file.type.startsWith('image/')).slice(0, 6)
    if (dropped.length >= 2) {
      const views = await Promise.all(dropped.map(sourceViewFromFile))
      setSelectedSourceViews(views)
      setSelectedImageData(null)
      setSelectedImagePath(views[0].path)
      setSelectedImagePreviewUrl(views[0].previewUrl)
      return
    }
    const file = dropped[0]
    if (!file || !file.type.startsWith('image/')) return

    setSelectedImagePreviewUrl(URL.createObjectURL(file))
    setSelectedSourceViews([])

    const filePath = (file as File & { path?: string }).path
    if (filePath) {
      setSelectedImageData(null)
      setSelectedImagePath(filePath)
    } else {
      // file.path unavailable (some Electron configs) — read directly via FileReader
      const reader = new FileReader()
      reader.onload = (ev) => {
        const dataUrl = ev.target?.result as string
        const base64 = dataUrl.split(',')[1]
        setSelectedImageData(base64)
        setSelectedImagePath('__blob__')
      }
      reader.readAsDataURL(file)
    }
  }, [setSelectedImagePath, setSelectedImagePreviewUrl, setSelectedImageData, setSelectedSourceViews, sourceViewFromFile])

  return (
    <div className="flex flex-col p-4 gap-3">
      <h2 className="text-xs font-semibold uppercase tracking-widest text-zinc-500">Input Image</h2>

      {/* Drop zone */}
      <div
        onClick={isGenerating ? undefined : handleFileSelect}
        onDrop={handleDrop}
        onDragOver={(e) => { e.preventDefault(); setIsDragging(true) }}
        onDragLeave={() => setIsDragging(false)}
        className={`
          relative aspect-square rounded-xl border-2 border-dashed
          flex items-center justify-center overflow-hidden
          transition-colors cursor-pointer
          ${isDragging ? 'border-accent bg-accent/10' : 'border-zinc-700 hover:border-zinc-500'}
          ${isGenerating ? 'cursor-not-allowed opacity-60' : ''}
        `}
      >
        {selectedSourceViews.length >= 2 ? (
          <div className="grid grid-cols-2 gap-1.5 w-full h-full p-2">
            {selectedSourceViews.slice(0, 4).map((view) => (
              <img key={view.id} src={view.previewUrl} alt={view.label ?? 'Source view'} className="w-full h-full object-cover rounded-lg" />
            ))}
          </div>
        ) : selectedImagePreviewUrl ? (
          <>
            <img
              src={selectedImagePreviewUrl}
              alt="Input"
              className="w-full h-full object-cover"
            />
            {!isGenerating && (
              <button
                onClick={(e) => {
                  e.stopPropagation()
                  setSelectedImagePath(null)
                  setSelectedImagePreviewUrl(null)
                  setSelectedImageData(null)
                  setSelectedSourceViews([])
                }}
                className="absolute top-2 right-2 w-6 h-6 rounded-full bg-black/70 hover:bg-black/90 text-zinc-300 hover:text-white flex items-center justify-center transition-colors"
              >
                <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <line x1="18" y1="6" x2="6" y2="18" />
                  <line x1="6" y1="6" x2="18" y2="18" />
                </svg>
              </button>
            )}
          </>
        ) : (
          <div className="flex flex-col items-center gap-2 text-zinc-600">
            <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1">
              <rect x="3" y="3" width="18" height="18" rx="2" />
              <circle cx="8.5" cy="8.5" r="1.5" />
              <polyline points="21 15 16 10 5 21" />
            </svg>
            <p className="text-xs text-center">Drop image here<br />or click to browse</p>
          </div>
        )}

        {/* Generating overlay */}
        {isGenerating && (
          <div className="absolute inset-0 bg-surface-500/80 flex items-center justify-center">
            <div className="w-8 h-8 border-2 border-accent border-t-transparent rounded-full animate-spin" />
          </div>
        )}
      </div>

      {selectedSourceViews.length >= 2 && !isGenerating && (
        <div className="flex flex-col gap-2">
          {selectedSourceViews.map((view, index) => (
            <div key={view.id} className="flex items-center gap-2">
              <img src={view.previewUrl} alt={view.label ?? 'Source view'} className="w-8 h-8 rounded object-cover border border-zinc-700" />
              <select
                value={view.label ?? ''}
                onChange={(e) => {
                  const value = e.target.value as SourceViewInput['label'] | ''
                  setSelectedSourceViews(selectedSourceViews.map((item) => (
                    item.id === view.id ? { ...item, label: value || undefined } : item
                  )))
                }}
                className="flex-1 px-2 py-1.5 rounded-lg bg-zinc-800 border border-zinc-700/50 text-zinc-300 text-xs"
              >
                <option value="">view {index + 1}</option>
                {VIEW_LABELS.map((label) => <option key={label} value={label}>{label}</option>)}
              </select>
              <button
                onClick={() => {
                  const next = selectedSourceViews.filter((item) => item.id !== view.id)
                  setSelectedSourceViews(next)
                  if (next.length < 2) {
                    setSelectedImagePath(null)
                    setSelectedImagePreviewUrl(null)
                  }
                }}
                className="w-7 h-7 rounded-lg bg-zinc-800 border border-zinc-700/50 text-zinc-400 hover:text-zinc-200"
              >
                x
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
