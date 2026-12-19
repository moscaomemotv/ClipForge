import { useEffect, useRef, useState } from 'react'
import { Film, Trash2, UploadCloud } from 'lucide-react'
import { api, fmtTime, upload, type Media } from '../lib/api'
import { ErrorNote } from './ui'

/** Upload por arrastar/soltar + biblioteca de videos ja enviados. */
export function MediaPicker({ selected, onSelect, hint }: {
  selected: Media | null; onSelect: (m: Media | null) => void; hint?: string
}) {
  const [items, setItems] = useState<Media[]>([])
  const [progress, setProgress] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [drag, setDrag] = useState(false)
  const input = useRef<HTMLInputElement>(null)

  const refresh = () => api.media().then(setItems).catch(() => {})
  useEffect(() => { refresh() }, [])

  async function send(file: File) {
    setError(null)
    setProgress(0)
    try {
      const m = await upload(file, setProgress)
      await refresh()
      onSelect(m)
    } catch (e: any) {
      setError(e.message)
    } finally {
      setProgress(null)
    }
  }

  async function remove(m: Media) {
    if (!window.confirm(`Apagar "${m.name}" da biblioteca?`)) return
    await api.deleteMedia(m.id)
    if (selected?.id === m.id) onSelect(null)
    refresh()
  }

  return (
    <div>
      <div
        onDragOver={(e) => { e.preventDefault(); setDrag(true) }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files[0]; if (f) send(f) }}
        onClick={() => input.current?.click()}
        className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed px-6 py-8 text-center transition
          ${drag ? 'border-cyan-300 bg-cyan-400/10' : 'border-slate-600/60 hover:border-cyan-400/70 hover:bg-white/5'}`}
      >
        <UploadCloud className="h-9 w-9 text-cyan-300" />
        <p className="font-medium">Arraste um vídeo aqui ou clique para escolher</p>
        <p className="text-xs text-slate-400">{hint ?? 'MP4, MOV, MKV, WEBM'}</p>
        <input ref={input} type="file" accept="video/*" hidden
          onChange={(e) => { const f = e.target.files?.[0]; if (f) send(f); e.target.value = '' }} />
        {progress !== null && (
          <div className="mt-3 h-1.5 w-full max-w-sm overflow-hidden rounded-full bg-slate-800">
            <div className="h-full bg-gradient-to-r from-cyan-400 to-fuchsia-500" style={{ width: `${progress * 100}%` }} />
          </div>
        )}
      </div>
      <ErrorNote error={error} />
      {items.length > 0 && (
        <div className="mt-4">
          <p className="label mb-2">Biblioteca</p>
          <div className="flex gap-3 overflow-x-auto pb-2">
            {items.map((m) => (
              <div key={m.id} onClick={() => onSelect(m)}
                className={`group relative w-40 shrink-0 cursor-pointer overflow-hidden rounded-xl border transition
                  ${selected?.id === m.id ? 'border-cyan-300 shadow-[0_0_18px_-4px_rgba(34,211,238,.8)]' : 'border-slate-700/60 hover:border-slate-500'}`}>
                {m.thumb ? <img src={m.thumb} className="h-24 w-full object-cover" />
                  : <div className="flex h-24 items-center justify-center bg-slate-900"><Film /></div>}
                <div className="bg-slate-950/80 px-2 py-1.5">
                  <p className="truncate text-xs">{m.name}</p>
                  <p className="text-[10px] text-slate-400">{fmtTime(m.duration)} · {m.width}×{m.height}</p>
                </div>
                <button onClick={(e) => { e.stopPropagation(); remove(m) }} title="Apagar"
                  className="absolute right-1 top-1 hidden rounded-lg bg-black/60 p-1 text-slate-300 hover:text-rose-300 group-hover:block">
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
