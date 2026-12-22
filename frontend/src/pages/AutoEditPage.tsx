import { useEffect, useState } from 'react'
import { AudioLines, Captions, Download, ImageIcon, Music, Palette, Rocket, Scissors, Sparkles, Type, Volume2, Wand, ZoomIn } from 'lucide-react'
import { api, fmtTime, type BrollInfo, type Media, type Presets } from '../lib/api'
import { useJob } from '../lib/useJob'
import { saveRender } from '../lib/cloud'
import { MediaPicker } from '../components/MediaPicker'
import { Card, DownloadLink, ErrorNote, Field, JobBar, Range, Toggle } from '../components/ui'
import { BrollPanel, BrollTimeline } from '../components/Broll'
import { Advanced, Choice } from '../components/Choice'

type Look = 'simples' | 'dinamico' | 'completo'
const LOOKS: { id: Look; title: string; desc: string }[] = [
  { id: 'simples', title: 'Simples', desc: 'Tira silêncios e hesitações, legenda, ajusta cor e som.' },
  { id: 'dinamico', title: 'Dinâmico', desc: 'O simples, mais zooms e efeitos sonoros nas palavras fortes.' },
  { id: 'completo', title: 'Completo', desc: 'O dinâmico, mais figuras do que você fala e trilha de fundo.' },
]
const MOODS: Record<string, string> = { calmo: 'Calma', inspirador: 'Inspiradora', energia: 'Energia', suspense: 'Suspense' }

/** Liga/desliga os extras. O b-roll do motor fica ligado se algum extra pela fala estiver ligado. */
function extras(o: Record<string, any>, x: { zoom?: boolean; sfx?: boolean; figures?: boolean; music?: boolean }) {
  const now = { zoom: o.motion.enabled, sfx: o.broll.enabled && o.broll.sfx, figures: o.broll.enabled && o.broll.visual !== false, music: o.music?.enabled, ...x }
  return { ...o, motion: { ...o.motion, enabled: now.zoom }, music: { ...o.music, enabled: !!now.music },
    broll: { ...o.broll, enabled: now.sfx || now.figures, sfx: now.sfx, visual: now.figures, motion: now.zoom, ai: true, online: true } }
}
const withLook = (o: Record<string, any>, l: Look) =>
  extras(o, { zoom: l !== 'simples', sfx: l !== 'simples', figures: l === 'completo', music: l === 'completo' })

export function AutoEditPage({ presets }: { presets: Presets | null }) {
  const [media, setMedia] = useState<Media | null>(null)
  const [o, setO] = useState<Record<string, any> | null>(null)
  const [model, setModel] = useState('small')
  const [error, setError] = useState<string | null>(null)
  const [brollInfo, setBrollInfo] = useState<BrollInfo | null>(null)
  useEffect(() => { api.brollInfo().then(setBrollInfo).catch(() => {}) }, [])
  const job = useJob((j) => {
    if (media) saveRender({ module: 'autoedit', title: `Edição: ${media.name}`, source_name: media.name,
      duration: j.result.report.output_duration, score: null, local_url: j.result.video, details: j.result.report }).catch(() => {})
  })

  useEffect(() => { if (presets && !o) setO(withLook(structuredClone(presets.autoedit_defaults), 'dinamico')) }, [presets])
  if (!o) return null
  const set = (group: string, key: string, v: any) => setO({ ...o, [group]: { ...o[group], [key]: v } })

  async function run() {
    if (!media) return
    setError(null)
    try { job.setJob(await api.runAutoEdit(media.id, o, model)) } catch (e: any) { setError(e.message) }
  }

  const r = job.job?.status === 'done' ? job.job.result : null

  const on = { zoom: !!o.motion.enabled, sfx: !!(o.broll?.enabled && o.broll.sfx), figures: !!(o.broll?.enabled && o.broll.visual !== false), music: !!o.music?.enabled }
  const look = LOOKS.find((l) => { const w = withLook(o, l.id); return w.motion.enabled === on.zoom && w.broll.enabled === !!o.broll?.enabled && w.broll.sfx === on.sfx && w.broll.visual === on.figures && w.music.enabled === on.music })?.id
  const ai = brollInfo?.local_ai
  const aiProblem = ai && (ai.image.problem ?? ai.text.problem)
  const download = ai && !aiProblem ? (['text', 'image'] as const).filter((k) => !ai[k].installed).reduce((a, k) => a + ai[k].size_gb, 0) : 0

  return (
    <div className="grid gap-5">
      <Card>
        <div className="grid grid-cols-1 gap-5">
          <MediaPicker selected={media} onSelect={setMedia} hint="Vídeo que você gravou, do jeito que saiu da câmera" />
          <div>
            <p className="label mb-2">Como você quer o vídeo</p>
            <div className="grid gap-2 md:grid-cols-3">
              {LOOKS.map((l) => <Choice key={l.id} on={look === l.id} onClick={() => setO(withLook(o, l.id))} title={l.title} desc={l.desc} />)}
            </div>
          </div>
          <div>
            <p className="label mb-2">Extras, ligue só o que quiser</p>
            <div className="grid grid-cols-2 gap-2 lg:grid-cols-5">
              <Choice on={o.captions.enabled} onClick={() => set('captions', 'enabled', !o.captions.enabled)} title="Legendas" icon={<Captions className="h-4 w-4" />} />
              <Choice on={on.zoom} onClick={() => setO(extras(o, { zoom: !on.zoom }))} title="Zooms e motions" icon={<ZoomIn className="h-4 w-4" />} />
              <Choice on={on.sfx} onClick={() => setO(extras(o, { sfx: !on.sfx }))} title="Efeitos sonoros" icon={<Volume2 className="h-4 w-4" />} />
              <Choice on={on.figures} onClick={() => setO(extras(o, { figures: !on.figures }))} title="Figuras da fala" icon={<ImageIcon className="h-4 w-4" />} />
              <Choice on={on.music} onClick={() => setO(extras(o, { music: !on.music }))} title="Trilha de fundo" icon={<Music className="h-4 w-4" />} />
            </div>
            {on.figures && aiProblem && <p className="mt-2 text-xs text-amber-200">{aiProblem} As figuras virão de fotos grátis da internet e de cartões animados.</p>}
            {on.figures && download > 0 && <p className="mt-2 text-xs text-amber-200">Na primeira vez, o app baixa a IA que desenha as figuras ({download.toFixed(0)} GB, grátis). Depois fica guardada no computador.</p>}
            {on.figures && ai && !aiProblem && <p className="mt-1 text-xs text-slate-500">Figuras: Powered by Stability AI</p>}
          </div>
          <div className="grid items-end gap-3 md:grid-cols-[1fr_1fr_auto]">
            <Field label="Formato do vídeo pronto">
              <select className="field" value={o.output.format} onChange={(e) => set('output', 'format', e.target.value)}>
                <option value="original">Igual ao gravado</option><option value="vertical">Vertical 9:16 (corta as laterais)</option>
              </select>
            </Field>
            {on.music ? (
              <Field label="Clima da trilha">
                <select className="field" value={o.music.mood} onChange={(e) => set('music', 'mood', e.target.value)}>
                  {Object.entries(MOODS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </Field>
            ) : <span />}
            <button className="btn btn-primary !px-6 !py-3" disabled={!media || job.running} onClick={run}><Wand className="h-5 w-5" />Editar automaticamente</button>
          </div>
        </div>
        <JobBar job={job.job} />
        <ErrorNote error={error} />
      </Card>

      {r && media && (
        <Card title="Resultado">
            <div className="grid gap-5 lg:grid-cols-2">
              <div><p className="label mb-2">Antes · {fmtTime(r.report.input_duration)}</p><video src={media.url} controls className="max-h-[60vh] w-full rounded-xl bg-black" /></div>
              <div><p className="label mb-2">Depois · {fmtTime(r.report.output_duration)}</p><video src={r.video} controls className="max-h-[60vh] w-full rounded-xl bg-black" /></div>
              {r.report.notes?.map((n: string) => <p key={n} className="text-xs text-amber-200 lg:col-span-2">{n}</p>)}
              <div className="flex flex-wrap gap-3 lg:col-span-2">
                <Stat k="Cortes" v={r.report.cuts} />
                <Stat k="Tempo removido" v={`${r.report.removed_seconds}s`} />
                <Stat k="Zooms" v={r.report.zooms ?? 0} />
                {r.report.broll?.length > 0 && <Stat k="Imagens pela fala" v={r.report.broll.filter((b: any) => b.display).length} />}
                {r.report.sfx > 0 && <Stat k="Efeitos sonoros" v={r.report.sfx} />}
                <div className="ml-auto flex gap-2">
                  <DownloadLink href={r.video}><Download className="h-4 w-4" />Baixar MP4</DownloadLink>
                  {r.srt && <DownloadLink href={r.srt}><Download className="h-4 w-4" />.SRT</DownloadLink>}
                </div>
              </div>
              <div className="lg:col-span-2"><BrollTimeline events={r.report.broll} /></div>
            </div>
        </Card>
      )}

      <Advanced>
      <div className="grid gap-5 lg:grid-cols-2 2xl:grid-cols-3">
        <Card title="Silêncios e pausas" icon={<Scissors className="h-5 w-5" />}
          right={<input type="checkbox" checked={o.silence.enabled} onChange={(e) => set('silence', 'enabled', e.target.checked)} />}>
          <div className={o.silence.enabled ? '' : 'pointer-events-none opacity-40'}>
            <Range label="Pausa mínima para cortar" value={o.silence.min_silence} min={0.2} max={1.5} step={0.05} unit="s" onChange={(v) => set('silence', 'min_silence', v)} />
            <Range label="Respiro antes/depois da fala" value={o.silence.padding} min={0.02} max={0.4} step={0.01} unit="s" onChange={(v) => set('silence', 'padding', v)} />
            <Field label="Limiar de silêncio" hint="Automático mede o ruído de fundo do seu vídeo">
              <select className="field" value={String(o.silence.threshold_db)} onChange={(e) => set('silence', 'threshold_db', e.target.value === 'auto' ? 'auto' : +e.target.value)}>
                <option value="auto">Automático</option>
                {[-50, -45, -40, -35, -30, -26].map((d) => <option key={d} value={d}>{d} dB</option>)}
              </select>
            </Field>
            <Toggle label="Remover hesitações (hum, ah, éé)" checked={o.silence.remove_fillers} onChange={(v) => set('silence', 'remove_fillers', v)} />
          </div>
        </Card>

        <Card title="Correção de cor" icon={<Palette className="h-5 w-5" />}
          right={<input type="checkbox" checked={o.color.enabled} onChange={(e) => set('color', 'enabled', e.target.checked)} />}>
          <div className={`grid gap-3 ${o.color.enabled ? '' : 'pointer-events-none opacity-40'}`}>
            <Range label="Intensidade da correção" value={o.color.strength} min={0} max={1.5} step={0.05} onChange={(v) => set('color', 'strength', v)} />
            <Range label="Saturação" value={o.color.saturation} min={0.6} max={1.6} step={0.02} onChange={(v) => set('color', 'saturation', v)} />
            <Range label="Balanço de branco automático" value={o.color.white_balance} min={0} max={1} step={0.05} onChange={(v) => set('color', 'white_balance', v)} />
            <Range label="Temperatura (frio ↔ quente)" value={o.color.temperature} min={-1} max={1} step={0.05} onChange={(v) => set('color', 'temperature', v)} />
            <Field label="LUT (look)">
              <select className="field" value={o.color.lut ?? ''} onChange={(e) => set('color', 'lut', e.target.value || null)}>
                <option value="">Nenhuma</option>
                {(presets?.luts ?? []).map((l) => <option key={l} value={l}>{l.replace('.cube', '').replace(/_/g, ' ')}</option>)}
              </select>
            </Field>
          </div>
        </Card>

        <Card title="Zooms e efeitos" icon={<Sparkles className="h-5 w-5" />}
          right={<input type="checkbox" checked={o.motion.enabled} onChange={(e) => set('motion', 'enabled', e.target.checked)} />}>
          <div className={o.motion.enabled ? '' : 'pointer-events-none opacity-40'}>
            <Toggle label="Zoom alternado nos jump cuts" hint="Esconde o pulo entre um corte e outro" checked={o.motion.jumpcut_zoom} onChange={(v) => set('motion', 'jumpcut_zoom', v)} />
            <Toggle label="Punch-in em frases de ênfase" hint="Zoom rápido em perguntas e exclamações" checked={o.motion.punch_in} onChange={(v) => set('motion', 'punch_in', v)} />
            <Range label="Intensidade do zoom" value={o.motion.intensity} min={0.3} max={2} step={0.05} onChange={(v) => set('motion', 'intensity', v)} />
          </div>
          <Toggle label="Vinheta sutil" checked={o.fx.vignette} onChange={(v) => set('fx', 'vignette', v)} />
          <Toggle label="Nitidez leve" checked={o.fx.sharpen} onChange={(v) => set('fx', 'sharpen', v)} />
        </Card>

        <Card title="Áudio: mix e master" icon={<AudioLines className="h-5 w-5" />}
          right={<input type="checkbox" checked={o.audio.enabled} onChange={(e) => set('audio', 'enabled', e.target.checked)} />}>
          <div className={`grid gap-1 ${o.audio.enabled ? '' : 'pointer-events-none opacity-40'}`}>
            <Field label="Redução de ruído">
              <select className="field" value={o.audio.denoise} onChange={(e) => set('audio', 'denoise', e.target.value)}>
                <option value="off">Desligada</option><option value="light">Leve</option><option value="strong">Forte</option>
              </select>
            </Field>
            <Toggle label="Filtro passa-alta (80 Hz)" checked={o.audio.highpass} onChange={(v) => set('audio', 'highpass', v)} />
            <Toggle label="EQ vocal (clareza e presença)" checked={o.audio.eq} onChange={(v) => set('audio', 'eq', v)} />
            <Toggle label="Compressor" checked={o.audio.compressor} onChange={(v) => set('audio', 'compressor', v)} />
            <Toggle label="De-esser" checked={o.audio.deesser} onChange={(v) => set('audio', 'deesser', v)} />
            <Range label="Loudness final" value={o.audio.loudness} min={-23} max={-9} step={0.5} unit=" LUFS" onChange={(v) => set('audio', 'loudness', v)} />
          </div>
        </Card>

        <Card title="Título e legendas" icon={<Type className="h-5 w-5" />}>
          <div className="grid gap-3">
            <Field label="Título animado no início (opcional)">
              <input className="field" value={o.title.text} placeholder="Ex.: 3 erros que travam seu canal" onChange={(e) => set('title', 'text', e.target.value)} />
            </Field>
            <Toggle label="Legendas automáticas" checked={o.captions.enabled} onChange={(v) => set('captions', 'enabled', v)} />
            {o.captions.enabled && (
              <Field label="Estilo da legenda">
                <select className="field" value={o.captions.style.preset} onChange={(e) => set('captions', 'style', { preset: e.target.value })}>
                  {Object.keys(presets?.presets ?? {}).map((p) => <option key={p}>{p}</option>)}
                </select>
              </Field>
            )}
          </div>
        </Card>

        <Card title="Saída" icon={<Rocket className="h-5 w-5" />}>
          <div className="grid gap-3">
            <div className="grid grid-cols-2 gap-3">
              <Field label="Resolução (lado menor)">
                <select className="field" value={o.output.max_short_side} onChange={(e) => set('output', 'max_short_side', +e.target.value)}>
                  <option value={720}>720p</option><option value={1080}>1080p</option><option value={2160}>4K (lento)</option>
                </select>
              </Field>
              <Field label="FPS">
                <select className="field" value={o.output.fps} onChange={(e) => set('output', 'fps', +e.target.value)}>
                  <option value={24}>24</option><option value={30}>30</option><option value={60}>60</option>
                </select>
              </Field>
            </div>
            <Field label="Modelo Whisper">
              <select className="field" value={model} onChange={(e) => setModel(e.target.value)}>
                {(presets?.whisper_models ?? ['small']).map((m) => <option key={m}>{m}</option>)}
              </select>
            </Field>
          </div>
        </Card>
      </div>

      {o.broll && <BrollPanel cfg={o.broll} info={brollInfo} onChange={(c) => setO({ ...o, broll: c })} />}
      </Advanced>
    </div>
  )
}

function Stat({ k, v }: { k: string; v: any }) {
  return (
    <div className="glass px-4 py-2">
      <p className="label">{k}</p>
      <p className="font-hud text-2xl text-cyan-200">{v}</p>
    </div>
  )
}
