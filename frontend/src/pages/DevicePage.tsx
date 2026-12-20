import { useEffect, useMemo, useRef, useState } from 'react'
import { AudioLines, Captions, Check, Copy, Cpu, Download, FileText, Film, Loader2, Scissors, Smartphone, Trash2, Wifi } from 'lucide-react'
import { Card, Field, Range } from '../components/ui'
import { PRESETS, styleFor, toSrt, type Word } from '../device/captions'
import { decodeAudio } from '../device/audio'
import { findHighlights } from '../device/highlights'
import { probe, remapWords, renderClip, renderSegments, type Frame } from '../device/render'
import { speechSegments } from '../device/silence'
import { transcribe, type ModelSize } from '../device/transcribe'
import { saveVideo } from '../device/save'
import { deleteSaved, listSaved, putSaved, type SavedClip } from '../device/library'
import { postText } from './ClipsPage'

export type Mode = 'clips' | 'captions' | 'silence'
type Step = { label: string; value: number }

/** Edita no proprio celular/PC, sem o motor: transcreve, acha os melhores trechos, enquadra e legenda. */
export function DevicePage({ initial = 'clips' }: { initial?: Mode }) {
  const [file, setFile] = useState<File | null>(null)
  const [info, setInfo] = useState<{ duration: number; width: number; height: number } | null>(null)
  const [mode, setMode] = useState<Mode>(initial)
  const [opts, setOpts] = useState({ preset: 'viral', frame: 'vertical' as Frame, model: 'base' as ModelSize, n: 3, min: 15, max: 45, captions: true, minSilence: 0.5, pad: 0.12 })
  const [step, setStep] = useState<Step | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState<SavedClip[]>([])
  const [fresh, setFresh] = useState<string[]>([])
  const busy = !!step
  const set = (k: string, v: any) => setOpts((o) => ({ ...o, [k]: v }))
  const supported = typeof (window as any).VideoEncoder !== 'undefined' && typeof OffscreenCanvas !== 'undefined'

  const reload = () => listSaved().then(setSaved).catch(() => {})
  useEffect(() => { reload() }, [])

  async function pick(f: File | undefined) {
    if (!f) return
    setError(null); setFile(f); setInfo(null)
    try { setInfo(await probe(f)) } catch { setError('Não consegui ler esse vídeo. Tente um MP4 ou MOV.') }
  }

  async function run() {
    if (!file || !info) return
    setError(null); setFresh([])
    try {
      setStep({ label: 'Lendo o áudio...', value: 0 })
      const audio = await decodeAudio(file)
      let words: Word[] = []
      if (opts.captions || mode === 'clips') {
        words = await transcribe(audio.pcm, opts.model, (stage, v) => setStep(stage === 'model'
          ? { label: 'Baixando o modelo de fala (só na primeira vez)...', value: v * 0.3 }
          : { label: 'Transcrevendo a fala...', value: 0.3 + v * 0.1 }))
        words = words.filter((w) => w.s < info.duration).map((w) => ({ ...w, e: Math.min(w.e, info.duration) }))
        if (!words.length && mode === 'clips') throw new Error('Não encontrei fala nesse vídeo para escolher os cortes.')
      }
      const ids: string[] = []
      const style = opts.captions ? styleFor(opts.preset) : null
      if (mode === 'silence') {
        const segs = speechSegments(audio.pcm, 16000, info.duration, { minSilence: opts.minSilence, pad: opts.pad })
        const kept = segs.reduce((n, x) => n + x.end - x.start, 0)
        setStep({ label: `Tirando ${fmt(info.duration - kept)} de silêncio...`, value: 0.4 })
        const blob = await renderSegments(file, segs, {
          words, frame: opts.frame, style, onProgress: (v) => setStep((s) => s && { ...s, value: 0.4 + 0.6 * v }),
        })
        const id = crypto.randomUUID()
        const title = file.name.replace(/\.[^.]+$/, '') + ' (sem silêncios)'
        await putSaved({ id, title, text: words.map((w) => w.w).join(' '), created: Date.now(), duration: kept, blob,
          srt: words.length ? toSrt(remapWords(words, segs)) : undefined })
        ids.push(id)
      }
      const parts = mode === 'silence' ? [] : mode === 'clips'
        ? findHighlights(words, audio.energy, audio.hop, opts.n, opts.min, Math.max(opts.max, opts.min + 5))
          .map((h) => ({ start: Math.min(h.start, info.duration - 1), end: Math.min(h.end, info.duration), title: h.title, text: h.text }))
          .filter((h) => h.end - h.start >= 1)
        : [{ start: 0, end: info.duration, title: file.name.replace(/\.[^.]+$/, ''), text: words.map((w) => w.w).join(' ') }]
      for (let i = 0; i < parts.length; i++) {
        const p = parts[i]
        const base = 0.4 + (0.6 * i) / parts.length
        setStep({ label: `Gerando ${mode === 'clips' ? `corte ${i + 1} de ${parts.length}` : 'o vídeo legendado'}...`, value: base })
        const blob = await renderClip(file, {
          start: p.start, end: p.end, words, frame: opts.frame, style,
          onProgress: (v) => setStep((s) => s && { ...s, value: base + (0.6 * v) / parts.length }),
        })
        const id = crypto.randomUUID()
        const local = remapWords(words, [p])
        await putSaved({ id, title: p.title, text: p.text, created: Date.now() + i, duration: p.end - p.start, blob,
          srt: local.length ? toSrt(local) : undefined })
        ids.push(id)
      }
      setFresh(ids)
      await reload()
      if (navigator.vibrate) navigator.vibrate(120)
    } catch (e: any) {
      setError(friendly(e))
    } finally {
      setStep(null)
    }
  }

  return (
    <div className="grid grid-cols-1 gap-5">
      <Card title="Editar neste aparelho" icon={<Smartphone className="h-5 w-5" />}>
        {!supported && (
          <p className="mb-4 rounded-xl border border-amber-400/30 bg-amber-950/30 px-4 py-3 text-sm text-amber-100">
            Este navegador não consegue gerar vídeo. Use o Chrome (Android/PC) ou o Safari atualizado (iPhone, iOS 17 ou mais novo).
          </p>
        )}
        <label className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed px-4 py-8 text-center transition
          ${file ? 'border-cyan-400/50 bg-cyan-400/5' : 'border-slate-600/60 hover:border-cyan-400/70'}`}>
          <Film className="h-8 w-8 text-cyan-300" />
          <span className="font-semibold">{file ? file.name : 'Escolher vídeo da galeria'}</span>
          <span className="text-xs text-slate-400">
            {info ? `${fmt(info.duration)} · ${info.width}x${info.height}` : 'MP4 ou MOV. Funciona melhor com vídeos de até 15 minutos.'}
          </span>
          <input type="file" accept="video/*" className="hidden" disabled={busy} onChange={(e) => pick(e.target.files?.[0])} />
        </label>

        <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-3">
          <button className={`btn ${mode === 'clips' ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setMode('clips')}><Scissors className="h-4 w-4" />Cortes virais</button>
          <button className={`btn ${mode === 'silence' ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setMode('silence')}><AudioLines className="h-4 w-4" />Tirar silêncios</button>
          <button className={`btn ${mode === 'captions' ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setMode('captions')}><Captions className="h-4 w-4" />Só legendar</button>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {mode === 'clips' && <>
            <Range label="Quantidade de cortes" value={opts.n} min={1} max={8} onChange={(v) => set('n', v)} />
            <Range label="Duração mínima" value={opts.min} min={5} max={60} unit="s" onChange={(v) => set('min', v)} />
            <Range label="Duração máxima" value={opts.max} min={10} max={90} unit="s" onChange={(v) => set('max', Math.max(v, opts.min + 5))} />
          </>}
          {mode === 'silence' && <>
            <Range label="Silêncio mínimo para cortar" value={opts.minSilence} min={0.2} max={2} step={0.1} unit="s" onChange={(v) => set('minSilence', v)} />
            <Range label="Folga em volta da fala" value={opts.pad} min={0} max={0.5} step={0.02} unit="s" onChange={(v) => set('pad', v)} />
          </>}
          <Field label="Formato">
            <select className="field" value={opts.frame} onChange={(e) => set('frame', e.target.value)}>
              <option value="vertical">Vertical 9:16 (centralizado)</option>
              <option value="vertical-fit">Vertical 9:16 (vídeo inteiro + fundo desfocado)</option>
              <option value="original">Manter o formato original</option>
            </select>
          </Field>
          <Field label="Estilo da legenda">
            <select className="field" value={opts.captions ? opts.preset : 'off'} onChange={(e) => e.target.value === 'off'
              ? set('captions', false) : setOpts((o) => ({ ...o, captions: true, preset: e.target.value }))}>
              {Object.entries(PRESETS).map(([k, p]) => <option key={k} value={k}>{p.label}</option>)}
              <option value="off">Sem legenda</option>
            </select>
          </Field>
          <Field label="Reconhecimento de fala" hint="O modelo é baixado uma vez e fica no aparelho.">
            <select className="field" value={opts.model} onChange={(e) => set('model', e.target.value)}>
              <option value="tiny">Rápido (40 MB)</option>
              <option value="base">Equilibrado (80 MB)</option>
              <option value="small">Preciso (250 MB, lento no celular)</option>
            </select>
          </Field>
        </div>

        <button className="btn btn-primary mt-5 w-full !py-3 text-base" disabled={!file || !info || busy || !supported} onClick={run}>
          {busy ? <Loader2 className="h-5 w-5 animate-spin" /> : <Cpu className="h-5 w-5" />}
          {mode === 'clips' ? 'Gerar cortes no aparelho' : mode === 'silence' ? 'Tirar silêncios no aparelho' : 'Legendar no aparelho'}
        </button>
        {step && (
          <div className="mt-4">
            <div className="mb-1 flex justify-between text-sm"><span>{step.label}</span><span className="font-mono text-cyan-200">{Math.round(step.value * 100)}%</span></div>
            <div className="h-2 overflow-hidden rounded-full bg-slate-800"><div className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-fuchsia-500 transition-all" style={{ width: `${step.value * 100}%` }} /></div>
            <p className="mt-2 text-xs text-slate-500">Deixe esta tela aberta. Tudo acontece no aparelho, nada é enviado.</p>
          </div>
        )}
        {error && <div className="mt-3 rounded-xl border border-rose-500/30 bg-rose-950/40 px-4 py-3 text-sm text-rose-200">{error}</div>}
        <p className="mt-4 flex items-start gap-2 text-xs text-slate-500">
          <Wifi className="mt-0.5 h-4 w-4 shrink-0" />
          Tudo roda neste aparelho, em qualquer lugar: nada é enviado. Para vídeos longos ou link do YouTube, abra o ClipForge do PC (turbo opcional).
        </p>
      </Card>

      {saved.length > 0 && (
        <Card title="Salvos neste aparelho" icon={<Download className="h-5 w-5" />}>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {saved.map((c) => <SavedCard key={c.id} clip={c} isNew={fresh.includes(c.id)} onDelete={async () => { await deleteSaved(c.id); reload() }} />)}
          </div>
        </Card>
      )}
    </div>
  )
}

function SavedCard({ clip, isNew, onDelete }: { clip: SavedClip; isNew: boolean; onDelete: () => void }) {
  const url = useMemo(() => URL.createObjectURL(clip.blob), [clip.blob])
  useEffect(() => () => URL.revokeObjectURL(url), [url])
  const [copied, setCopied] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => { if (isNew) ref.current?.scrollIntoView({ behavior: 'smooth', block: 'center' }) }, [isNew])
  const name = `clipforge-${clip.title.slice(0, 40).replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '').toLowerCase() || 'video'}.mp4`
  return (
    <div ref={ref} className={`glass overflow-hidden p-3 ${isNew ? 'ring-2 ring-cyan-400/60' : ''}`}>
      <video src={url} controls playsInline className="max-h-[70vh] w-full rounded-xl bg-black object-contain" />
      <p className="mt-3 line-clamp-2 text-sm font-semibold">{clip.title}</p>
      <p className="text-xs text-slate-500">{fmt(clip.duration)} · {(clip.blob.size / 1e6).toFixed(1)} MB · {new Date(clip.created).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <button className="btn btn-primary" onClick={() => saveVideo(clip.blob, name)}><Download className="h-4 w-4" />Salvar</button>
        <button className="btn btn-ghost" onClick={() => navigator.clipboard.writeText(postText(clip)).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500) })}>
          {copied ? <Check className="h-4 w-4 text-emerald-400" /> : <Copy className="h-4 w-4" />}Post
        </button>
        {clip.srt && <button className="btn btn-ghost" title="Legenda para CapCut, Premiere ou YouTube" onClick={() => saveVideo(new Blob([clip.srt!], { type: 'application/x-subrip' }), name.replace(/\.mp4$/, '.srt'))}><FileText className="h-4 w-4" />.srt</button>}
        <button className="btn btn-ghost" title="Apagar deste aparelho" onClick={onDelete}><Trash2 className="h-4 w-4" /></button>
      </div>
    </div>
  )
}

const fmt = (s: number) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`

function friendly(e: any): string {
  const m = String(e?.message ?? e)
  if (/fetch|network|Failed to load/i.test(m)) return 'Não consegui baixar o modelo de fala. Confira a internet e tente de novo (só precisa na primeira vez).'
  if (/memory|allocation|RangeError/i.test(m)) return 'O vídeo é grande demais para este aparelho. Tente um trecho menor ou use o PC.'
  return m
}
