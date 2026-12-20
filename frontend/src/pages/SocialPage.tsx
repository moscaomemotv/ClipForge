import { useEffect, useState } from 'react'
import { Download, Film, Link as LinkIcon, Rocket, Share2 } from 'lucide-react'
import { api, fmtTime, type Media, type Network, type Platform } from '../lib/api'
import { useJob } from '../lib/useJob'
import { saveRender } from '../lib/cloud'
import { MediaPicker } from '../components/MediaPicker'
import { Card, DownloadLink, ErrorNote, Field, JobBar, Range, Toggle } from '../components/ui'
import { AccountsPanel, CopyBtn, NetBadge, PublishPanel } from '../components/Social'

const ALL = ['tiktok', 'instagram', 'youtube', 'facebook', 'kwai']
const PRESETS: Record<string, string> = { viral: 'Viral (amarelo, pop)', highlight: 'Destaque (Anton verde)', karaoke: 'Karaokê', word: 'Uma palavra', minimal: 'Minimalista' }

/** Pacote de cortes verticais para as redes. Com `fixed`, vira a pagina de Shorts do YouTube. */
export function SocialPage({ platforms, reload, fixed }: { platforms: Platform[]; reload: () => void; fixed?: string[] }) {
  const [nets, setNets] = useState<Record<string, Network>>({})
  const [chosen, setChosen] = useState<string[]>(fixed ?? ['tiktok', 'instagram', 'youtube'])
  const [media, setMedia] = useState<Media | null>(null)
  const [url, setUrl] = useState('')
  const [n, setN] = useState(5)
  const [minD, setMinD] = useState(20)
  const [maxD, setMaxD] = useState(55)
  const [captions, setCaptions] = useState(true)
  const [preset, setPreset] = useState('viral')
  const [error, setError] = useState<string | null>(null)
  const job = useJob((j) => {
    for (const c of j.result.clips) {
      saveRender({ module: 'social', title: c.title || `Corte ${c.index}`, source_name: media?.name ?? url, duration: c.end - c.start,
        score: c.score ?? null, local_url: c.video, details: { networks: j.result.networks } }).catch(() => {})
    }
  })
  useEffect(() => { api.networks().then(setNets).catch(() => {}) }, [])
  const r = job.job?.status === 'done' ? job.job.result : null
  // pagina de uma rede so (Instagram, TikTok...): YouTube Shorts tem a propria pagina na area YouTube
  const single = fixed && fixed.length === 1 && fixed[0] !== 'youtube' ? fixed[0] : null
  const toggle = (id: string) => setChosen(chosen.includes(id) ? chosen.filter((x) => x !== id) : [...chosen, id])

  async function run() {
    setError(null)
    try {
      job.setJob(await api.socialRun({ media_id: url ? null : media?.id, url: url || null, n_clips: n, min_dur: minD, max_dur: maxD,
        captions, style: { preset }, networks: chosen, reframe: 'auto' }))
    } catch (e: any) { setError(e.message) }
  }

  return (
    <div className="grid gap-5">
      {!fixed && <AccountsPanel only={['instagram', 'tiktok', 'facebook', 'kwai']} title="Suas redes" platforms={platforms} reload={reload} />}
      {single && (
        <>
          <div className="glass flex items-center gap-4 p-4">
            <NetBadge id={single} size={44} />
            <div className="min-w-0">
              <p className="font-hud text-3xl tracking-wide">{nets[single]?.label ?? single}</p>
              <p className="text-sm text-slate-400">{nets[single]?.tip} {nets[single] && `Duração máxima: ${Math.round(nets[single].max_dur / 60 * 10) / 10} min.`}</p>
            </div>
          </div>
          <AccountsPanel only={[single]} title={`Conta do ${nets[single]?.label ?? single}`} platforms={platforms} reload={reload} />
        </>
      )}

      <Card title={single ? `Gerar vídeos para o ${nets[single]?.label ?? single}` : fixed ? 'Shorts a partir do vídeo longo' : 'Gerar conteúdo para as redes'} icon={<Film className="h-5 w-5" />}>
        <MediaPicker selected={media} onSelect={(m) => { setMedia(m); setUrl('') }} hint="Vídeo longo, live ou podcast" />
        <div className="mt-3 flex items-center gap-2">
          <LinkIcon className="h-4 w-4 text-slate-500" />
          <input className="field" placeholder="...ou cole um link do YouTube" value={url} onChange={(e) => setUrl(e.target.value)} />
        </div>
      </Card>

      <div className="grid gap-5 lg:grid-cols-2">
        {!fixed && (
          <Card title="Para quais redes?" icon={<Share2 className="h-5 w-5" />}>
            <div className="grid gap-2 sm:grid-cols-2">
              {ALL.map((id) => (
                <label key={id} className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 ${chosen.includes(id) ? 'border-cyan-400/60 bg-cyan-400/5' : 'border-slate-700/60'}`}>
                  <input type="checkbox" className="mt-1" checked={chosen.includes(id)} onChange={() => toggle(id)} />
                  <NetBadge id={id} size={24} />
                  <span className="min-w-0">
                    <span className="block text-sm font-semibold">{nets[id]?.label ?? id}</span>
                    <span className="block text-xs text-slate-400">{nets[id]?.tip}</span>
                  </span>
                </label>
              ))}
            </div>
          </Card>
        )}
        <Card title="Cortes" icon={<Rocket className="h-5 w-5" />}>
          <Range label="Quantos cortes" value={n} min={1} max={15} onChange={setN} />
          <Range label="Duração mínima" value={minD} min={8} max={90} unit="s" onChange={setMinD} />
          <Range label="Duração máxima" value={maxD} min={15} max={180} unit="s" onChange={setMaxD} />
          <Toggle label="Legenda animada" checked={captions} onChange={setCaptions} />
          {captions && (
            <Field label="Estilo da legenda">
              <select className="field" value={preset} onChange={(e) => setPreset(e.target.value)}>
                {Object.entries(PRESETS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </select>
            </Field>
          )}
          <p className="mt-2 text-xs text-slate-500">Para templates com motion graphics e marca d'água, use Ferramentas &gt; Cortes.</p>
        </Card>
      </div>

      <div><button className="btn btn-primary !px-6 !py-3" disabled={(!media && !url) || !chosen.length || job.running} onClick={run}><Rocket className="h-5 w-5" />Gerar {single ? `vídeos para o ${nets[single]?.label ?? single}` : fixed ? 'Shorts' : 'pacote para as redes'}</button></div>
      <ErrorNote error={error} />
      <JobBar job={job.job} />

      {r && (
        <div className="grid gap-4">
          {r.clips.map((c: any) => <ClipResult key={c.video} clip={c} nets={r.networks} platforms={platforms} />)}
        </div>
      )}
    </div>
  )
}

function ClipResult({ clip, nets, platforms }: { clip: any; nets: string[]; platforms: Platform[] }) {
  const [tab, setTab] = useState(nets[0])
  const post = clip.posts?.[tab] ?? { title: clip.title, caption: '' }
  const publishable = ['youtube', 'instagram', 'tiktok'].includes(tab)
  return (
    <Card>
      <div className="grid gap-4 md:grid-cols-[220px_1fr]">
        <video src={clip.video} controls className="aspect-[9/16] w-full rounded-xl bg-black object-contain" />
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <p className="font-hud text-2xl tracking-wide">{clip.title || `Corte ${clip.index}`}</p>
            {clip.score != null && <span className="rounded-lg bg-emerald-400/15 px-2 py-0.5 text-xs text-emerald-300">nota {Math.round(clip.score)}</span>}
            <span className="text-xs text-slate-400">{fmtTime(clip.end - clip.start)}</span>
            <span className="ml-auto"><DownloadLink href={clip.video}><Download className="h-4 w-4" />Baixar</DownloadLink></span>
          </div>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {nets.map((id) => (
              <button key={id} onClick={() => setTab(id)} className={`flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs ${tab === id ? 'bg-slate-700 text-white' : 'bg-slate-900/60 text-slate-400'}`}>
                <NetBadge id={id} size={18} />{id}{clip.fits && clip.fits[id] === false && ' (longo demais)'}
              </button>
            ))}
          </div>
          <div className="mt-3 rounded-xl bg-slate-950/50 p-3 text-sm">
            <div className="mb-1 flex items-center justify-between"><span className="label">Texto do post</span><CopyBtn text={tab === 'youtube' ? `${post.title}\n\n${post.caption}` : post.caption} /></div>
            {tab === 'youtube' && <p className="font-semibold">{post.title}</p>}
            <p className="whitespace-pre-wrap text-slate-300">{post.caption}</p>
          </div>
          {publishable && (
            <details className="mt-3">
              <summary className="cursor-pointer text-sm text-cyan-200">Publicar em {tab}</summary>
              <div className="mt-3">
                <PublishPanel video={clip.video} platforms={platforms} allowed={[tab]} kind="short"
                  defaults={{ title: post.title, description: tab === 'youtube' ? post.caption : post.caption, tags: post.hashtags }} />
              </div>
            </details>
          )}
        </div>
      </div>
    </Card>
  )
}
