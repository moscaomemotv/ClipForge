import { useEffect, useRef, useState } from 'react'
import { Download, Merge, Sparkles, Trash2, Wand2, Clapperboard, RefreshCcw } from 'lucide-react'
import { api, engine, fmtTime, type Block, type Captions, type Media, type Presets } from '../lib/api'
import { useJob } from '../lib/useJob'
import { saveRender } from '../lib/cloud'
import { MediaPicker } from '../components/MediaPicker'
import { CaptionOverlay, StylePanel, resolveStyle } from '../components/Captions'
import { Card, DownloadLink, ErrorNote, Field, JobBar } from '../components/ui'
import { Advanced, Choice } from '../components/Choice'

const LOOK: Record<string, [string, string]> = {
  viral: ['Viral', 'Grande, amarelo na palavra'], karaoke: ['Karaokê', 'Acende conforme fala'], highlight: ['Destaque', 'Verde na palavra'],
  word: ['Uma palavra', 'Uma por vez, no meio'], minimal: ['Discreta', 'Caixa escura, menor'],
}

export function CaptionsPage({ presets }: { presets: Presets | null }) {
  const [media, setMedia] = useState<Media | null>(null)
  const [caps, setCaps] = useState<Captions | null>(null)
  const [model, setModel] = useState('small')
  const [prompt, setPrompt] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [dirty, setDirty] = useState(false)
  const video = useRef<HTMLVideoElement>(null)
  const [now, setNow] = useState(0)

  const [preset, setPreset] = useState('viral')

  const tr = useJob(async (j) => {
    if (!media) return
    setCaps(await api.captions(media.id))
    if (j.result.video) {
      render.setJob(j)
      saveRender({ module: 'captions', title: `Legenda: ${media.name}`, source_name: media.name,
        duration: media.duration, score: null, local_url: j.result.video }).catch(() => {})
    }
  })
  const render = useJob((j) => {
    if (media) saveRender({ module: 'captions', title: `Legenda: ${media.name}`, source_name: media.name,
      duration: media.duration, score: null, local_url: j.result.video }).catch(() => {})
  })

  useEffect(() => {
    setCaps(null); setError(null); render.setJob(null); tr.setJob(null)
    if (media?.has_transcript) api.captions(media.id).then(setCaps).catch(() => {})
  }, [media?.id])

  // salva automaticamente 1 s depois da ultima edicao
  useEffect(() => {
    if (!dirty || !media || !caps) return
    const t = setTimeout(() => { api.saveCaptions(media.id, caps).catch((e) => setError(e.message)); setDirty(false) }, 1000)
    return () => clearTimeout(t)
  }, [caps, dirty])

  const style = caps ? resolveStyle(caps.style, presets) : null
  const update = (c: Captions) => { setCaps(c); setDirty(true) }
  const setBlock = (i: number, b: Block | null) => {
    if (!caps) return
    const blocks = [...caps.blocks]
    if (b) blocks[i] = b; else blocks.splice(i, 1)
    update({ ...caps, blocks })
  }

  async function transcribe(auto: boolean) {
    if (!media) return
    setError(null)
    render.setJob(null)
    try { tr.setJob(await api.transcribe(media.id, model, prompt || undefined, auto ? { preset } : caps?.style, auto ? !!prompt : true, auto)) }
    catch (e: any) { setError(e.message) }
  }

  async function regroup() {
    if (!media || !caps) return
    await api.saveCaptions(media.id, caps)
    setCaps(await api.regroup(media.id, caps.style))
  }

  async function exportVideo() {
    if (!media || !caps) return
    setError(null)
    try { await api.saveCaptions(media.id, caps); render.setJob(await api.renderCaptions(media.id, caps)) }
    catch (e: any) { setError(e.message) }
  }

  const activeIdx = caps ? caps.blocks.findIndex((b) => now >= b.s && now < b.e) : -1

  return (
    <div className="grid grid-cols-1 gap-5">
      <Card>
        <MediaPicker selected={media} onSelect={setMedia} />
        {media && (
          <div className="mt-5 grid gap-4">
          <div>
            <p className="label mb-2">Estilo da legenda</p>
            <div className="grid grid-cols-2 gap-2 md:grid-cols-5">
              {Object.keys(presets?.presets ?? {}).map((k) => <Choice key={k} on={preset === k} onClick={() => setPreset(k)} title={LOOK[k]?.[0] ?? k} desc={LOOK[k]?.[1]} />)}
            </div>
          </div>
          <button className="btn btn-primary justify-self-start !px-6 !py-3" disabled={tr.running || render.running} onClick={() => transcribe(true)}>
            <Wand2 className="h-5 w-5" />Legendar automaticamente
          </button>
          <Advanced title="Nomes difíceis e modelo de fala">
          <div className="grid items-end gap-3 md:grid-cols-[160px_1fr_auto]">
            <Field label="Modelo Whisper" hint="small = rápido · medium = mais preciso">
              <select className="field" value={model} onChange={(e) => setModel(e.target.value)}>
                {(presets?.whisper_models ?? ['small']).map((m) => <option key={m}>{m}</option>)}
              </select>
            </Field>
            <Field label="Vocabulário (opcional)" hint="Nomes próprios, marcas e gírias ajudam a transcrição">
              <input className="field" value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder="Ex.: ClipForge, Marcelo, Reels, TikTok" />
            </Field>
            <button className="btn btn-ghost" disabled={tr.running} onClick={() => transcribe(false)}>
              <Wand2 className="h-4 w-4" />Só transcrever
            </button>
          </div>
          </Advanced>
          </div>
        )}
        <JobBar job={tr.job} />
        <ErrorNote error={error} />
        {render.job?.status === 'done' && (
          <div className="mt-5 grid justify-items-center gap-3">
            <video src={render.job.result.video} controls className="max-h-[60vh] rounded-xl bg-black" />
            <div className="flex flex-wrap items-center gap-3">
              <DownloadLink href={render.job.result.video}><Download className="h-4 w-4" />Baixar MP4</DownloadLink>
              <span className="text-xs text-slate-400">Alguma palavra errada? Corrija abaixo e exporte de novo.</span>
            </div>
          </div>
        )}
      </Card>

      {media && caps && style && (
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
          <Card title="Preview" icon={<Sparkles className="h-5 w-5" />}
            right={<span className="text-xs text-slate-400">{caps.blocks.length} blocos{dirty ? ' · salvando...' : ' · salvo'}</span>}>
            <div className="relative mx-auto flex max-h-[70vh] items-center justify-center overflow-hidden rounded-xl bg-black">
              <video ref={video} src={media.url} controls className="max-h-[70vh] w-full"
                onTimeUpdate={(e) => setNow(e.currentTarget.currentTime)} />
              <CaptionOverlay videoRef={video} blocks={caps.blocks} style={style} videoW={media.width} videoH={media.height} />
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              <button className="btn btn-primary" disabled={render.running} onClick={exportVideo}>
                <Clapperboard className="h-4 w-4" />Exportar vídeo legendado
              </button>
              <DownloadLink href={engine(`/api/captions/${media.id}/export/srt`)}><Download className="h-4 w-4" />.SRT</DownloadLink>
              <DownloadLink href={engine(`/api/captions/${media.id}/export/vtt`)}><Download className="h-4 w-4" />.VTT</DownloadLink>
              <DownloadLink href={engine(`/api/captions/${media.id}/export/ass`)}><Download className="h-4 w-4" />.ASS</DownloadLink>
            </div>
            {render.running && <JobBar job={render.job} />}
            {render.job?.status === 'error' && <JobBar job={render.job} />}
          </Card>

          <Card title="Estilo" right={
            <button className="btn btn-ghost !px-3 !py-1.5 text-xs" onClick={regroup} title="Refazer a quebra em blocos com o número de palavras escolhido">
              <RefreshCcw className="h-3.5 w-3.5" />Reaplicar blocos
            </button>}>
            <StylePanel style={style} presets={presets} onChange={(s) => update({ ...caps, style: s })} />
          </Card>

          <Card title="Editor de texto" className="xl:col-span-2">
            <p className="mb-3 text-xs text-slate-400">Clique no tempo para pular até o trecho, edite o texto direto no campo e clique numa palavra para destacá-la com a cor de destaque.</p>
            <div className="grid max-h-[55vh] gap-2 overflow-y-auto pr-1">
              {caps.blocks.map((b, i) => (
                <BlockRow key={i} block={b} active={i === activeIdx}
                  onSeek={() => { if (video.current) { video.current.currentTime = b.s + 0.01 } }}
                  onChange={(nb) => setBlock(i, nb)}
                  onDelete={() => setBlock(i, null)}
                  onMerge={i < caps.blocks.length - 1 ? () => {
                    const n = caps.blocks[i + 1]
                    const blocks = [...caps.blocks]
                    blocks.splice(i, 2, { s: b.s, e: n.e, words: [...b.words, ...n.words] })
                    update({ ...caps, blocks })
                  } : undefined} />
              ))}
            </div>
          </Card>
        </div>
      )}
    </div>
  )
}

function BlockRow({ block, active, onSeek, onChange, onDelete, onMerge }: {
  block: Block; active: boolean; onSeek: () => void; onChange: (b: Block) => void; onDelete: () => void; onMerge?: () => void
}) {
  const text = block.words.map((w) => w.w).join(' ')
  const [draft, setDraft] = useState(text)
  useEffect(() => setDraft(text), [text])

  function commit() {
    const tokens = draft.trim().split(/\s+/).filter(Boolean)
    if (!tokens.length || draft === text) return setDraft(text)
    if (tokens.length === block.words.length) {
      onChange({ ...block, words: block.words.map((w, i) => ({ ...w, w: tokens[i] })) })
    } else { // redistribui o tempo proporcionalmente ao tamanho das palavras
      const total = tokens.reduce((a, t) => a + t.length, 0)
      let acc = block.s
      const dur = block.e - block.s
      onChange({ ...block, words: tokens.map((t) => {
        const d = (t.length / total) * dur
        const w = { w: t, s: +acc.toFixed(3), e: +(acc + d).toFixed(3), emph: false }
        acc += d
        return w
      }) })
    }
  }

  return (
    <div className={`grid items-center gap-2 rounded-xl border px-3 py-2 md:grid-cols-[150px_1fr_auto]
      ${active ? 'border-cyan-400/70 bg-cyan-400/10' : 'border-slate-700/50 bg-slate-900/30'}`}>
      <div className="flex items-center gap-1 font-mono text-xs">
        <button className="text-cyan-300 hover:underline" onClick={onSeek}>{fmtTime(block.s)}</button>
        <span className="text-slate-500">→</span>
        <input type="number" step="0.05" className="field !w-20 !px-2 !py-1 text-xs" value={block.e.toFixed(2)}
          onChange={(e) => {
            const v = parseFloat(e.target.value)
            if (v > block.s) onChange({ ...block, e: v, words: block.words.map((w) => ({ ...w, e: Math.min(w.e, v) })) })
          }} />
      </div>
      <div className="flex flex-col gap-1">
        <input className="field !py-1.5" value={draft} onChange={(e) => setDraft(e.target.value)} onBlur={commit}
          onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()} />
        <div className="flex flex-wrap gap-1">
          {block.words.map((w, i) => (
            <button key={i} title="Clique para destacar esta palavra"
              onClick={() => onChange({ ...block, words: block.words.map((x, j) => j === i ? { ...x, emph: !x.emph } : x) })}
              className={`rounded px-1.5 text-[11px] ${w.emph ? 'bg-yellow-400/25 text-yellow-200' : 'bg-white/5 text-slate-400'}`}>
              {w.w}
            </button>
          ))}
        </div>
      </div>
      <div className="flex gap-1">
        {onMerge && <button className="btn btn-ghost !p-2" title="Juntar com o próximo" onClick={onMerge}><Merge className="h-4 w-4" /></button>}
        <button className="btn btn-ghost !p-2 hover:!text-rose-300" title="Apagar bloco" onClick={onDelete}><Trash2 className="h-4 w-4" /></button>
      </div>
    </div>
  )
}
