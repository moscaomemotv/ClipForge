import { useEffect, useState } from 'react'
import { AudioLines, Download, ImageIcon, Mic, Music, Rocket, Sparkles, Upload, Wand, SquarePlay } from 'lucide-react'
import { api, fmtTime, type Media, type Platform, type YoutubeOptions } from '../lib/api'
import { useJob } from '../lib/useJob'
import { saveRender } from '../lib/cloud'
import { MediaPicker } from '../components/MediaPicker'
import { Card, DownloadLink, ErrorNote, Field, JobBar, Range, Toggle } from '../components/ui'
import { CopyBtn, PublishPanel } from '../components/Social'
import { BROLL_DEFAULT, BrollPanel, BrollTimeline, type BrollCfg } from '../components/Broll'

export function YouTubeStudioPage({ platforms }: { platforms: Platform[] }) {
  const [opts, setOpts] = useState<YoutubeOptions | null>(null)
  const [media, setMedia] = useState<Media | null>(null)
  const [style, setStyle] = useState('auto')
  const [voice, setVoice] = useState<string>('')
  const [title, setTitle] = useState('')
  const [sfxOn, setSfxOn] = useState(true)
  const [density, setDensity] = useState<number | null>(null)
  const [sfxVol, setSfxVol] = useState(1)
  const [musicOn, setMusicOn] = useState(true)
  const [musicFile, setMusicFile] = useState('')
  const [musicVol, setMusicVol] = useState<number | null>(null)
  const [narr, setNarr] = useState({ enabled: false, text: '', voice: '', rate: 0 })
  const [thumbTexts, setThumbTexts] = useState(['', '', ''])
  const [accent, setAccent] = useState('#FFE600')
  const [broll, setBroll] = useState<BrollCfg>(BROLL_DEFAULT)
  const [brollTouched, setBrollTouched] = useState(false)
  const [model, setModel] = useState('small')
  const [error, setError] = useState<string | null>(null)
  const [thumbSel, setThumbSel] = useState(0)
  const [post, setPost] = useState({ title: '', description: '' })
  const job = useJob((j) => {
    setThumbSel(0)
    setPost({ title: j.result.post.titles[0] ?? '', description: j.result.post.description })
    if (media) saveRender({ module: 'youtube', title: `YouTube: ${title || media.name}`, source_name: media.name,
      duration: j.result.report.output_duration, score: null, local_url: j.result.video, details: { style: j.result.style } }).catch(() => {})
  })
  useEffect(() => { api.youtubeOptions().then(setOpts).catch((e) => setError(e.message)) }, [])

  const st = opts && style !== 'auto' ? opts.styles[style] : null
  const r = job.job?.status === 'done' ? job.job.result : null
  // sem mexer no painel, quem decide e o estilo (Marketing liga sozinho; no automatico, se detectar marketing)
  const brollShown: BrollCfg = brollTouched ? broll : { ...broll, enabled: style === 'auto' ? false : !!st?.broll }

  async function run() {
    if (!media) return
    setError(null)
    try {
      job.setJob(await api.youtubeEdit({
        media_id: media.id, style, voice: voice || null, title, model,
        sfx: { enabled: sfxOn, ...(density != null ? { density } : {}), ...(st ? { volume: st.sfx.volume * sfxVol } : {}) },
        music: { enabled: musicOn, file: musicFile || null, ...(musicVol != null ? { volume: musicVol } : {}) },
        narration: narr,
        broll: brollTouched ? broll : {},
        thumbnail: { enabled: true, texts: thumbTexts.filter(Boolean), accent },
      }))
    } catch (e: any) { setError(e.message) }
  }

  return (
    <div className="grid gap-5">
      <Card title="Vídeo longo para o YouTube" icon={<SquarePlay className="h-5 w-5 text-red-400" />}>
        <MediaPicker selected={media} onSelect={setMedia} hint="Seu vídeo bruto (horizontal 16:9)" />
      </Card>

      <Card title="Estilo do vídeo" icon={<Wand className="h-5 w-5" />}>
        <p className="mb-3 text-sm text-slate-400">Define cortes, cor, zooms, efeitos sonoros, trilha e tratamento de voz. No automático o ClipForge escolhe pelo que você fala no vídeo.</p>
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
          <StyleCard active={style === 'auto'} onClick={() => setStyle('auto')} emoji="✨" label="Automático" desc="Detecta o estilo pela fala e pelo ritmo." />
          {opts && Object.entries(opts.styles).map(([id, s]) => (
            <StyleCard key={id} active={style === id} onClick={() => setStyle(id)} emoji={s.emoji} label={s.label} desc={s.description} />
          ))}
        </div>
      </Card>

      <div className="grid gap-5 lg:grid-cols-2 2xl:grid-cols-4">
        <Card title="Voz" icon={<Mic className="h-5 w-5" />}>
          <Field label="Melhoria de voz">
            <select className="field" value={voice} onChange={(e) => setVoice(e.target.value)}>
              <option value="">Do estilo{st ? ` (${opts?.voices[st.voice]})` : ''}</option>
              {opts && Object.entries(opts.voices).map(([id, l]) => <option key={id} value={id}>{l}</option>)}
            </select>
          </Field>
          <p className="mt-2 text-xs text-slate-500">Redução de ruído, EQ, compressor, de-esser e volume padrão do YouTube (-14 LUFS).</p>
          <div className="mt-3 border-t border-slate-800 pt-3">
            <Toggle label="Narração com voz de IA no início" hint="Grátis. Vozes locais funcionam offline; troque a voz padrão ou clone a sua na área Voz." checked={narr.enabled} onChange={(v) => setNarr({ ...narr, enabled: v })} />
            {narr.enabled && (
              <div className="grid gap-2">
                <textarea className="field min-h-20" placeholder="Ex.: Você não vai acreditar no que aconteceu nesse vídeo..." value={narr.text} onChange={(e) => setNarr({ ...narr, text: e.target.value })} />
                <select className="field" value={narr.voice} onChange={(e) => setNarr({ ...narr, voice: e.target.value })}>
                  <option value="">Minha voz padrão{opts?.tts_default ? ` (${opts.tts_voices[opts.tts_default] ?? opts.tts_default})` : ''}</option>
                  {opts && Object.entries(opts.tts_voices).map(([id, l]) => <option key={id} value={id}>{l}</option>)}
                </select>
                <Range label="Velocidade" value={narr.rate} min={-30} max={30} unit="%" onChange={(v) => setNarr({ ...narr, rate: v })} />
              </div>
            )}
          </div>
        </Card>

        <Card title="Efeitos sonoros" icon={<AudioLines className="h-5 w-5" />}
          right={<input type="checkbox" checked={sfxOn} onChange={(e) => setSfxOn(e.target.checked)} />}>
          <div className={sfxOn ? '' : 'pointer-events-none opacity-40'}>
            <p className="mb-2 text-xs text-slate-400">{st ? `Nos zooms: ${st.sfx.zoom.join(', ') || 'nenhum'} · abertura: ${st.sfx.intro ?? 'nenhum'}` : 'Escolhidos pelo estilo detectado.'}</p>
            <Range label="Quantidade" value={density ?? st?.sfx.density ?? 0.6} min={0} max={1} step={0.05} onChange={setDensity} />
            <Range label="Volume" value={sfxVol} min={0.2} max={1.6} step={0.05} onChange={setSfxVol} unit="x" />
            <p className="text-xs text-slate-500">Biblioteca: {opts?.sfx.length ?? 0} sons em <code>assets/sfx</code>. Jogue seus .wav/.mp3 lá.</p>
          </div>
        </Card>

        <Card title="Trilha de fundo" icon={<Music className="h-5 w-5" />}
          right={<input type="checkbox" checked={musicOn} onChange={(e) => setMusicOn(e.target.checked)} />}>
          <div className={musicOn ? '' : 'pointer-events-none opacity-40'}>
            <Field label="Música" hint={opts?.music.length ? 'Abaixa sozinha quando você fala (ducking).' : 'Coloque músicas livres de direitos em assets/music (pastas por clima: alegre, lofi, energia, cinematico, epico).'}>
              <select className="field" value={musicFile} onChange={(e) => setMusicFile(e.target.value)}>
                <option value="">Automática pelo estilo{st ? ` (${st.music.mood})` : ''}</option>
                {opts?.music.map((m) => <option key={m} value={m}>{m}</option>)}
              </select>
            </Field>
            <Range label="Volume da trilha" value={musicVol ?? st?.music.volume ?? 0.1} min={0} max={0.4} step={0.01} onChange={setMusicVol} />
          </div>
        </Card>

        <Card title="Título e thumbnail" icon={<ImageIcon className="h-5 w-5" />}>
          <Field label="Título do vídeo" hint="Aparece animado nos 3 primeiros segundos e vira sugestão de título/thumbnail.">
            <input className="field" value={title} maxLength={100} onChange={(e) => setTitle(e.target.value)} />
          </Field>
          <p className="label mt-3">Textos das 3 thumbnails (vazio = automático)</p>
          <div className="mt-1.5 grid gap-1.5">
            {thumbTexts.map((t, i) => (
              <input key={i} className="field !py-1.5" placeholder={['GANHEI R$ 10 MIL', 'EU NÃO ACREDITEI', 'O SEGREDO DO...'][i]} value={t}
                onChange={(e) => setThumbTexts(thumbTexts.map((x, k) => (k === i ? e.target.value : x)))} />
            ))}
          </div>
          <Field label="Cor de destaque"><input type="color" className="h-9 w-full rounded-lg bg-transparent" value={accent} onChange={(e) => setAccent(e.target.value)} /></Field>
        </Card>
      </div>

      <BrollPanel cfg={brollShown} info={opts?.broll ?? null}
        onChange={(c) => { setBroll(c); setBrollTouched(true) }}
        styleHint={!brollTouched ? (style === 'auto' ? 'No automático liga sozinho quando a fala é de marketing/vendas.' : st?.broll ? 'Ligado pelo estilo escolhido.' : '') : ''} />

      <div className="flex flex-wrap items-center gap-3">
        <button className="btn btn-primary !px-6 !py-3" disabled={!media || job.running} onClick={run}><Rocket className="h-5 w-5" />Editar para o YouTube</button>
        <select className="field !w-auto" value={model} onChange={(e) => setModel(e.target.value)} title="Modelo do Whisper">
          {['small', 'medium', 'large-v3-turbo'].map((m) => <option key={m} value={m}>Transcrição: {m}</option>)}
        </select>
      </div>
      <ErrorNote error={error} />
      <JobBar job={job.job} />

      {r && (
        <div className="grid gap-5 xl:grid-cols-[1.4fr_1fr]">
          <Card title={`Pronto · ${r.style_label}`} icon={<Sparkles className="h-5 w-5" />}
            right={<DownloadLink href={r.video}><Download className="h-4 w-4" />Baixar MP4</DownloadLink>}>
            <video src={r.video} controls className="w-full rounded-xl bg-black" />
            <div className="mt-3 flex flex-wrap gap-2 text-xs text-slate-300">
              <Chip>{fmtTime(r.report.input_duration)} → {fmtTime(r.report.output_duration)}</Chip>
              <Chip>{r.report.cuts} cortes</Chip><Chip>{r.report.zooms ?? 0} zooms</Chip>
              <Chip>{r.report.sfx} efeitos sonoros</Chip>
              {r.report.broll?.length > 0 && <Chip>{r.report.broll.length} imagens pela fala</Chip>}
              {r.report.music && <Chip>trilha: {r.report.music}</Chip>}
              {r.report.narration && <Chip>narração IA</Chip>}
              {r.report.style_detected && <Chip>estilo detectado ({r.report.style_detected.palavras_por_minuto} palavras/min)</Chip>}
            </div>
            {r.notes?.map((n: string) => <p key={n} className="mt-2 text-xs text-amber-200">{n}</p>)}
            <BrollTimeline events={r.report.broll} />
            <p className="label mt-5">Thumbnails (clique para escolher a que vai pro YouTube)</p>
            <div className="mt-2 grid gap-2 sm:grid-cols-3">
              {r.thumbnails.map((t: any, i: number) => (
                <button key={t.url} onClick={() => setThumbSel(i)} className={`overflow-hidden rounded-xl ring-2 transition ${thumbSel === i ? 'ring-cyan-400' : 'ring-transparent hover:ring-slate-600'}`}>
                  <img src={t.url} className="aspect-video w-full object-cover" />
                </button>
              ))}
            </div>
            {r.thumbnails[thumbSel] && <a className="mt-2 inline-flex items-center gap-1 text-xs text-cyan-200 underline" href={r.thumbnails[thumbSel].url} download>Baixar thumbnail</a>}
          </Card>
          <Card title="Publicar no canal" icon={<Upload className="h-5 w-5" />}>
            <p className="label">Sugestões de título</p>
            <div className="mb-3 mt-1.5 flex flex-wrap gap-1.5">
              {r.post.titles.map((t: string) => (
                <button key={t} onClick={() => setPost({ ...post, title: t })} className={`rounded-lg px-2.5 py-1 text-xs ${post.title === t ? 'bg-cyan-400/20 text-cyan-100' : 'bg-slate-800/70 text-slate-300 hover:bg-slate-700'}`}>{t}</button>
              ))}
            </div>
            <div className="mb-3 flex items-center gap-2"><span className="label">Descrição com capítulos</span><CopyBtn text={post.description} /></div>
            <PublishPanel video={r.video} platforms={platforms} allowed={['youtube']} kind="video"
              thumbnail={r.thumbnails[thumbSel]?.url} defaults={{ ...post, tags: r.post.tags }} />
          </Card>
        </div>
      )}
    </div>
  )
}

function StyleCard({ active, onClick, emoji, label, desc }: { active: boolean; onClick: () => void; emoji: string; label: string; desc: string }) {
  return (
    <button onClick={onClick} className={`rounded-xl border p-3 text-left transition ${active ? 'border-cyan-400/70 bg-cyan-400/10 shadow-[0_0_20px_-6px_rgba(34,211,238,.7)]' : 'border-slate-700/60 bg-slate-900/40 hover:border-slate-500'}`}>
      <p className="flex items-center gap-2 font-semibold"><span className="text-xl">{emoji}</span>{label}</p>
      <p className="mt-1 text-xs text-slate-400">{desc}</p>
    </button>
  )
}

function Chip({ children }: { children: React.ReactNode }) {
  return <span className="rounded-lg bg-slate-800/70 px-2 py-1">{children}</span>
}
