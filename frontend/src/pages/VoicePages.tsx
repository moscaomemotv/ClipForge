import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AudioLines, Check, Cpu, Download, FileAudio, Globe, Loader2, Mic, Play, ShieldCheck, Square, Star,
  Trash2, Upload, UserRound, Wand2 } from 'lucide-react'
import { api, uploadVoiceSample, type Job, type Media, type VoiceCatalog, type VoiceProfile } from '../lib/api'
import { useJob } from '../lib/useJob'
import { MediaPicker } from '../components/MediaPicker'
import { Card, DownloadLink, ErrorNote, Field, JobBar, Range, Toggle } from '../components/ui'

// ------------------------------------------------------------------ comum

function useCatalog() {
  const [cat, setCat] = useState<VoiceCatalog | null>(null)
  const [error, setError] = useState<string | null>(null)
  const load = useCallback(() => api.voiceCatalog().then(setCat).catch((e) => setError(e.message)), [])
  useEffect(() => { load() }, [load])
  return { cat, load, error, setError }
}

function voiceLabel(cat: VoiceCatalog | null, ref: string) {
  if (!cat) return ref
  const p = cat.profiles.find((x) => x.ref === ref)
  if (p) return `${p.name} (sua voz)`
  const v = cat.voices.find((x) => x.id === ref)
  return v ? `${v.label} (${v.gender})` : ref
}

export function VoiceSelect({ cat, value, onChange, allowDefault }: {
  cat: VoiceCatalog | null; value: string; onChange: (v: string) => void; allowDefault?: boolean
}) {
  return (
    <select className="field" value={value} onChange={(e) => onChange(e.target.value)}>
      {allowDefault && <option value="">Minha voz padrão ({voiceLabel(cat, cat?.settings.default_voice ?? '')})</option>}
      {!!cat?.profiles.length && (
        <optgroup label="Suas vozes clonadas (local)">
          {cat.profiles.map((p) => <option key={p.ref} value={p.ref}>{p.name}</option>)}
        </optgroup>
      )}
      <optgroup label="Vozes locais (offline, Piper)">
        {cat?.voices.filter((v) => v.engine === 'piper').map((v) => <option key={v.id} value={v.id}>{v.label} · {v.gender}</option>)}
      </optgroup>
      <optgroup label="Vozes online (Edge, precisa de internet)">
        {cat?.voices.filter((v) => v.engine === 'edge').map((v) => <option key={v.id} value={v.id}>{v.label} · {v.gender}</option>)}
      </optgroup>
    </select>
  )
}

/** Toca uma previa curta da voz. Vozes locais respondem na hora; a clonada passa pela fila. */
function PreviewButton({ voice, rate = 0, pitch = 0, exaggeration = 0.5, text, small }: {
  voice: string; rate?: number; pitch?: number; exaggeration?: number; text?: string; small?: boolean
}) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const audio = useRef<HTMLAudioElement | null>(null)
  const play = (url: string) => { audio.current?.pause(); audio.current = new Audio(url); audio.current.play().catch(() => {}) }
  const job = useJob((j) => { setBusy(false); play(j.result.audio) })
  useEffect(() => { if (job.job && ['error', 'canceled'].includes(job.job.status)) { setBusy(false); setErr(job.job.error) } }, [job.job])
  async function go() {
    setErr(null); setBusy(true)
    try {
      const r = await api.voicePreview({ voice, rate, pitch, exaggeration, text: text || undefined })
      if (r.audio) { setBusy(false); play(r.audio) } else if (r.job) job.setJob(r.job)
    } catch (e: any) { setBusy(false); setErr(e.message) }
  }
  return (
    <span className="inline-flex flex-col">
      <button className={`btn btn-ghost ${small ? '!px-3 !py-1.5 text-xs' : ''}`} disabled={busy || !voice} onClick={go}
        title={job.job?.message}>
        {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
        {busy ? (job.running ? `${Math.round((job.job?.progress ?? 0) * 100)}%` : 'Gerando...') : 'Ouvir'}
      </button>
      {err && <span className="mt-1 max-w-64 text-xs text-rose-300">{err}</span>}
    </span>
  )
}

const engineBadge = (offline: boolean) => offline
  ? <span className="inline-flex items-center gap-1 rounded-full bg-emerald-400/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-300"><Cpu className="h-3 w-3" />local</span>
  : <span className="inline-flex items-center gap-1 rounded-full bg-sky-400/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-sky-300"><Globe className="h-3 w-3" />online</span>

// ------------------------------------------------------------------ Vozes (trocar a voz da IA)

export function VoicesPage() {
  const { cat, load, error, setError } = useCatalog()
  const [s, setS] = useState({ default_voice: '', rate: 0, pitch: 0, exaggeration: 0.5 })
  const [text, setText] = useState('')
  const [saved, setSaved] = useState(false)
  useEffect(() => { if (cat) setS(cat.settings) }, [cat])

  async function save(patch: Partial<typeof s>) {
    const next = { ...s, ...patch }
    setS(next); setError(null)
    try { await api.voiceSettings(next); setSaved(true); setTimeout(() => setSaved(false), 1500); load() } catch (e: any) { setError(e.message) }
  }

  const cards = cat ? [
    ...cat.profiles.map((p) => ({ id: p.ref, label: p.name, desc: `Sua voz clonada · ${p.seconds}s de amostra`, gender: 'clonada', offline: true, clone: true })),
    ...cat.voices.map((v) => ({ id: v.id, label: v.label, desc: v.desc + (v.engine === 'piper' && !v.downloaded ? ' · baixa ~60 MB no 1º uso' : ''), gender: v.gender, offline: v.offline, clone: false })),
  ] : []

  return (
    <div className="grid gap-5">
      <Card title="Voz da IA nos seus vídeos" icon={<AudioLines className="h-5 w-5" />}
        right={saved ? <span className="flex items-center gap-1 text-xs text-emerald-300"><Check className="h-4 w-4" />salvo</span> : null}>
        <p className="mb-4 text-sm text-slate-400">
          A voz marcada como <b className="text-amber-200">padrão</b> é usada em toda narração gerada por IA (Estúdio do YouTube e Texto em voz),
          a não ser que você escolha outra na hora. Vozes <b>locais</b> são geradas pelo próprio ClipForge; as <b>online</b> usam um serviço gratuito da Microsoft.
        </p>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {cards.map((c) => {
            const isDef = s.default_voice === c.id
            return (
              <div key={c.id} className={`rounded-2xl border p-4 transition ${isDef ? 'border-amber-300/50 bg-amber-300/5' : 'border-slate-800 bg-slate-950/40'}`}>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="flex items-center gap-2 font-semibold">{c.clone ? <UserRound className="h-4 w-4 text-fuchsia-300" /> : <Mic className="h-4 w-4 text-cyan-300" />}{c.label}</p>
                    <p className="text-xs text-slate-500">{c.gender} · {c.desc}</p>
                  </div>
                  {engineBadge(c.offline)}
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <PreviewButton small voice={c.id} rate={s.rate} pitch={s.pitch} exaggeration={s.exaggeration} text={text} />
                  <button className={`btn !px-3 !py-1.5 text-xs ${isDef ? 'btn-ghost text-amber-200' : 'btn-ghost'}`} disabled={isDef}
                    onClick={() => save({ default_voice: c.id })}>
                    <Star className={`h-4 w-4 ${isDef ? 'fill-amber-300 text-amber-300' : ''}`} />{isDef ? 'Padrão' : 'Usar como padrão'}
                  </button>
                </div>
              </div>
            )
          })}
        </div>
        <ErrorNote error={error} />
      </Card>

      <Card title="Ajuste fino" icon={<Wand2 className="h-5 w-5" />}>
        <div className="grid gap-4 md:grid-cols-3">
          <Range label="Velocidade" value={s.rate} min={-40} max={40} unit="%" onChange={(v) => setS({ ...s, rate: v })} />
          <Range label="Tom" value={s.pitch} min={-6} max={6} step={0.5} unit=" st" onChange={(v) => setS({ ...s, pitch: v })} />
          <Range label="Emoção (voz clonada)" value={s.exaggeration} min={0.25} max={1.2} step={0.05} onChange={(v) => setS({ ...s, exaggeration: v })} />
        </div>
        <Field label="Frase para testar" hint="Deixe vazio para usar a frase padrão.">
          <input className="field" placeholder={cat?.preview_text} value={text} onChange={(e) => setText(e.target.value)} maxLength={400} />
        </Field>
        <div className="mt-3 flex flex-wrap gap-2">
          <button className="btn btn-primary" onClick={() => save({})}><Check className="h-4 w-4" />Salvar como padrão</button>
          <PreviewButton voice={s.default_voice} rate={s.rate} pitch={s.pitch} exaggeration={s.exaggeration} text={text} />
        </div>
        <p className="mt-3 text-xs text-slate-500">Tom em semitons (st). "Emoção" deixa a voz clonada mais contida (baixo) ou mais expressiva (alto).</p>
      </Card>
    </div>
  )
}

// ------------------------------------------------------------------ Clonar minha voz

const READ_TEXT = 'Oi, tudo bem? Hoje eu vou te mostrar uma coisa muito legal. Presta atenção, porque esse detalhe faz toda a diferença ' +
  'no resultado final. Se você gostou, já deixa o seu like e compartilha com quem precisa ver isso. Valeu, até o próximo vídeo!'

export function ClonePage() {
  const { cat, load, error, setError } = useCatalog()
  const install = useJob(() => load())
  const [blob, setBlob] = useState<{ data: Blob; name: string; url: string } | null>(null)
  const [rec, setRec] = useState<MediaRecorder | null>(null)
  const [secs, setSecs] = useState(0)
  const [name, setName] = useState('Minha voz')
  const [kind, setKind] = useState<'own' | 'authorized'>('own')
  const [speaker, setSpeaker] = useState('')
  const [agree, setAgree] = useState(false)
  const [sending, setSending] = useState(false)
  const [consent, setConsent] = useState<any>(null)
  const timer = useRef<ReturnType<typeof setInterval>>(undefined)
  const fileInput = useRef<HTMLInputElement>(null)

  async function startRec() {
    setError(null)
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: true, autoGainControl: true } })
      const r = new MediaRecorder(stream)
      const parts: Blob[] = []
      r.ondataavailable = (e) => e.data.size && parts.push(e.data)
      r.onstop = () => {
        stream.getTracks().forEach((t) => t.stop())
        const data = new Blob(parts, { type: r.mimeType || 'audio/webm' })
        setBlob({ data, name: `gravacao.${(r.mimeType || 'audio/webm').includes('ogg') ? 'ogg' : 'webm'}`, url: URL.createObjectURL(data) })
        clearInterval(timer.current)
        setRec(null)
      }
      r.start()
      setRec(r); setSecs(0); setBlob(null)
      timer.current = setInterval(() => setSecs((x) => { if (x + 1 >= 30) r.stop(); return x + 1 }), 1000)
    } catch {
      setError('Não consegui acessar o microfone. Permita o microfone no navegador (ícone do cadeado) ou envie um arquivo de áudio.')
    }
  }

  async function create() {
    if (!blob) return
    setSending(true); setError(null)
    try {
      await uploadVoiceSample(blob.data, blob.name, { name, consent_kind: kind, speaker_name: speaker, consent_accepted: String(agree) })
      setBlob(null); setAgree(false)
      load()
    } catch (e: any) { setError(e.message) } finally { setSending(false) }
  }

  async function remove(p: VoiceProfile) {
    if (!window.confirm(`Apagar a voz "${p.name}"? A amostra é apagada (o registro de consentimento continua guardado).`)) return
    await api.voiceDelete(p.id).catch((e) => setError(e.message))
    load()
  }

  const ready = cat?.clone.installed
  const canSend = !!blob && agree && speaker.trim().length > 1 && !sending

  return (
    <div className="grid gap-5">
      <Card title="Motor de clonagem" icon={<Cpu className="h-5 w-5" />}>
        <p className="text-sm text-slate-400">
          A clonagem roda no próprio ClipForge com o <b>{cat?.clone.engine ?? 'Chatterbox Multilingual'}</b>, de código aberto. Sua voz não é enviada para outro serviço.
          A amostra e a voz ficam guardadas só neste computador.
        </p>
        <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
          {ready
            ? <span className="flex items-center gap-2 text-emerald-300"><Check className="h-4 w-4" />Instalado{cat?.clone.model_downloaded ? ' · modelo baixado' : ' · o modelo (~3 GB) baixa no 1º uso'}</span>
            : <span className="text-amber-200">Ainda não instalado. Na 1ª vez baixa ~1,5 GB (PyTorch CPU) + ~3 GB do modelo de voz.</span>}
          <button className="btn btn-ghost" disabled={install.running} onClick={async () => install.setJob(await api.voiceCloneInstall())}>
            <Download className="h-4 w-4" />{ready ? 'Reinstalar / baixar modelo' : 'Instalar motor de clonagem'}
          </button>
        </div>
        <JobBar job={install.job} />
      </Card>

      <div className="grid gap-5 xl:grid-cols-2">
        <Card title="1. Amostra da voz" icon={<Mic className="h-5 w-5" />}>
          <p className="mb-2 text-sm text-slate-400">Grave de 10 a 20 segundos num lugar silencioso, falando natural. Pode ler o texto abaixo:</p>
          <p className="mb-3 rounded-xl bg-slate-950/60 p-3 text-sm italic text-slate-300">"{READ_TEXT}"</p>
          <div className="flex flex-wrap items-center gap-2">
            {rec
              ? <button className="btn btn-primary !bg-rose-500/80" onClick={() => rec.stop()}><Square className="h-4 w-4" />Parar ({secs}s)</button>
              : <button className="btn btn-primary" onClick={startRec}><Mic className="h-4 w-4" />Gravar agora</button>}
            <button className="btn btn-ghost" onClick={() => fileInput.current?.click()}><Upload className="h-4 w-4" />Enviar arquivo</button>
            <input ref={fileInput} type="file" accept="audio/*,video/*" hidden onChange={(e) => {
              const f = e.target.files?.[0]; if (f) setBlob({ data: f, name: f.name, url: URL.createObjectURL(f) }); e.target.value = ''
            }} />
            {rec && <span className="flex items-center gap-2 text-xs text-rose-300"><span className="h-2 w-2 animate-pulse rounded-full bg-rose-400" />gravando · para sozinho em 30 s</span>}
          </div>
          {blob && <div className="mt-3 flex items-center gap-2"><FileAudio className="h-4 w-4 text-cyan-300" /><audio controls src={blob.url} className="h-9 w-full" /></div>}
          <p className="mt-2 text-xs text-slate-500">O ClipForge limpa ruído e silêncios. Mínimo {cat?.consent.min_seconds ?? 6} s de fala, usa até {cat?.consent.max_seconds ?? 40} s.</p>
        </Card>

        <Card title="2. Autorização" icon={<ShieldCheck className="h-5 w-5" />}>
          <div className="grid gap-3">
            <Field label="Nome desta voz"><input className="field" value={name} onChange={(e) => setName(e.target.value)} maxLength={60} /></Field>
            <div className="grid gap-2 sm:grid-cols-2">
              {(['own', 'authorized'] as const).map((k) => (
                <button key={k} onClick={() => setKind(k)}
                  className={`rounded-xl border p-3 text-left text-sm ${kind === k ? 'border-cyan-300/60 bg-cyan-300/10' : 'border-slate-800 bg-slate-950/40'}`}>
                  <b>{k === 'own' ? 'É a minha voz' : 'É de outra pessoa'}</b>
                  <span className="block text-xs text-slate-400">{k === 'own' ? 'Eu gravei a amostra.' : 'Tenho autorização dela.'}</span>
                </button>
              ))}
            </div>
            <Field label={kind === 'own' ? 'Seu nome completo' : 'Nome completo da pessoa dona da voz'}>
              <input className="field" value={speaker} onChange={(e) => setSpeaker(e.target.value)} maxLength={80} />
            </Field>
            <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-amber-300/30 bg-amber-950/20 p-3 text-sm">
              <input type="checkbox" className="mt-1" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
              <span>
                {cat?.consent.texts[kind]}
                <span className="mt-1 block text-xs text-amber-200/80">{cat?.consent.rules}</span>
              </span>
            </label>
            <button className="btn btn-primary" disabled={!canSend} onClick={create}>
              {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Wand2 className="h-4 w-4" />}Criar voz clonada
            </button>
            <p className="text-xs text-slate-500">A confirmação fica registrada com data, hora e a impressão digital da amostra.</p>
          </div>
        </Card>
      </div>
      <ErrorNote error={error} />

      <Card title="Suas vozes clonadas" icon={<UserRound className="h-5 w-5" />}>
        {!cat?.profiles.length && <p className="text-sm text-slate-500">Nenhuma voz clonada ainda.</p>}
        <div className="grid gap-3 lg:grid-cols-2">
          {cat?.profiles.map((p) => (
            <div key={p.id} className="rounded-2xl border border-slate-800 bg-slate-950/40 p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="font-semibold">{p.name} {cat.settings.default_voice === p.ref && <span className="ml-1 text-xs text-amber-300">★ padrão</span>}</p>
                  <p className="text-xs text-slate-500">{p.consent.kind === 'own' ? 'Voz própria' : 'Autorizada'} de {p.consent.speaker_name} · {p.seconds}s · {new Date(p.consent.confirmed_at).toLocaleString()}</p>
                </div>
                <button className="text-slate-500 hover:text-rose-300" title="Apagar" onClick={() => remove(p)}><Trash2 className="h-4 w-4" /></button>
              </div>
              <audio controls src={api.voiceSampleUrl(p.id)} className="mt-3 h-9 w-full" />
              <div className="mt-3 flex flex-wrap gap-2">
                {ready ? <PreviewButton small voice={p.ref} /> : <span className="text-xs text-amber-200">Instale o motor para ouvir a voz clonada.</span>}
                <button className="btn btn-ghost !px-3 !py-1.5 text-xs" disabled={cat.settings.default_voice === p.ref}
                  onClick={async () => { await api.voiceSettings({ default_voice: p.ref }).catch((e) => setError(e.message)); load() }}>
                  <Star className="h-4 w-4" />Usar nos próximos vídeos
                </button>
                <button className="btn btn-ghost !px-3 !py-1.5 text-xs" onClick={async () => setConsent(await api.voiceConsent(p.id))}>
                  <ShieldCheck className="h-4 w-4" />Ver autorização
                </button>
              </div>
            </div>
          ))}
        </div>
        {consent && (
          <div className="mt-4 rounded-xl bg-slate-950/70 p-4 text-xs text-slate-300">
            <div className="mb-2 flex items-center justify-between"><b className="text-sm">Registro de consentimento</b>
              <button className="text-slate-500 hover:text-slate-200" onClick={() => setConsent(null)}>fechar</button></div>
            <p>{consent.declaration}</p>
            <p className="mt-2 text-slate-500">Dono da voz: {consent.speaker_name} · confirmado em {new Date(consent.confirmed_at).toLocaleString()} ·
              termos {consent.terms_version} · amostra sha256 {String(consent.sample_sha256).slice(0, 16)}… · id {consent.id}</p>
          </div>
        )}
      </Card>
    </div>
  )
}

// ------------------------------------------------------------------ Texto em voz

const SCRIPT_EXAMPLE = `Narrador: Você sabia que dá para editar um vídeo inteiro sem sair do PC?
[pausa 1]
Ana: Sério? Como assim?
Narrador: É só usar o ClipForge. [pausa] Olha só.`

export function TtsPage() {
  const { cat } = useCatalog()
  const [mode, setMode] = useState<'text' | 'script'>('text')
  const [text, setText] = useState('')
  const [voice, setVoice] = useState('')
  const [speakers, setSpeakers] = useState<Record<string, string>>({})
  const [rate, setRate] = useState<number | null>(null)
  const [pitch, setPitch] = useState<number | null>(null)
  const [fmt, setFmt] = useState<'mp3' | 'wav'>('mp3')
  const [onVideo, setOnVideo] = useState(false)
  const [media, setMedia] = useState<Media | null>(null)
  const [apply, setApply] = useState({ mode: 'mix', at: 0, original_volume: 0.35 })
  const [error, setError] = useState<string | null>(null)
  const job = useJob()
  const r = job.job?.status === 'done' ? job.job.result : null
  const st = cat?.settings

  const names = useMemo(() => {
    if (mode !== 'script') return []
    const found = new Set<string>()
    for (const line of text.split('\n')) {
      const m = line.trim().match(/^([\wÀ-ÿ][\wÀ-ÿ .'-]{0,30}):\s+\S/)
      if (m) found.add(m[1].trim())
    }
    return [...found].slice(0, 8)
  }, [text, mode])

  async function run() {
    setError(null)
    try {
      const spk = Object.fromEntries(names.map((n) => [n, speakers[n] || voice || st?.default_voice || '']))
      const body: any = { text, voice: voice || null, script: mode === 'script', speakers: spk, format: fmt,
        rate: rate ?? st?.rate ?? 0, pitch: pitch ?? st?.pitch ?? 0, exaggeration: st?.exaggeration ?? 0.5,
        name: text.trim().split(/\s+/).slice(0, 4).join(' ') || 'narracao' }
      if (onVideo) {
        if (!media) { setError('Escolha o vídeo onde a voz vai entrar.'); return }
        Object.assign(body, { media_id: media.id, apply })
      }
      job.setJob(await api.voiceTts(body) as Job)
    } catch (e: any) { setError(e.message) }
  }

  return (
    <div className="grid gap-5">
      <Card title="Texto em voz" icon={<AudioLines className="h-5 w-5" />}
        right={<div className="flex rounded-xl bg-slate-950/60 p-1 text-xs">
          {(['text', 'script'] as const).map((m) => (
            <button key={m} onClick={() => setMode(m)} className={`rounded-lg px-3 py-1.5 ${mode === m ? 'bg-white/10 text-white' : 'text-slate-400'}`}>
              {m === 'text' ? 'Texto livre' : 'Roteiro'}
            </button>
          ))}
        </div>}>
        <textarea className="field min-h-48 font-mono text-sm" value={text} onChange={(e) => setText(e.target.value)} maxLength={cat?.max_text ?? 20000}
          placeholder={mode === 'script' ? SCRIPT_EXAMPLE : 'Escreva ou cole o texto que vai virar áudio...'} />
        <div className="mt-1 flex flex-wrap justify-between gap-2 text-xs text-slate-500">
          <span>{mode === 'script'
            ? <>Use <code>[pausa 2]</code> para pausar, <code>Nome: fala</code> para personagens e <code>[voz: ...]</code> para trocar a voz.</>
            : 'Pontuação ajuda: vírgula e ponto viram pausas naturais.'}</span>
          <span>{text.length.toLocaleString()} / {(cat?.max_text ?? 20000).toLocaleString()}</span>
        </div>
        {mode === 'script' && !text && <button className="btn btn-ghost mt-2 !py-1.5 text-xs" onClick={() => setText(SCRIPT_EXAMPLE)}>Usar exemplo</button>}
      </Card>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Voz" icon={<Mic className="h-5 w-5" />}>
          <div className="grid gap-3">
            <Field label={mode === 'script' && names.length ? 'Voz do narrador (texto sem nome)' : 'Voz'}>
              <div className="flex gap-2">
                <VoiceSelect cat={cat} value={voice} onChange={setVoice} allowDefault />
                <PreviewButton voice={voice || st?.default_voice || ''} rate={rate ?? st?.rate} pitch={pitch ?? st?.pitch} exaggeration={st?.exaggeration} />
              </div>
            </Field>
            {names.map((n) => (
              <Field key={n} label={`Voz de "${n}"`}>
                <VoiceSelect cat={cat} value={speakers[n] ?? ''} onChange={(v) => setSpeakers({ ...speakers, [n]: v })} allowDefault />
              </Field>
            ))}
            <Range label="Velocidade" value={rate ?? st?.rate ?? 0} min={-40} max={40} unit="%" onChange={setRate} />
            <Range label="Tom" value={pitch ?? st?.pitch ?? 0} min={-6} max={6} step={0.5} unit=" st" onChange={setPitch} />
          </div>
        </Card>

        <Card title="Saída" icon={<Download className="h-5 w-5" />}>
          <div className="grid gap-3">
            <Field label="Formato do áudio">
              <select className="field" value={fmt} onChange={(e) => setFmt(e.target.value as any)}>
                <option value="mp3">MP3 (menor, para postar)</option>
                <option value="wav">WAV (sem perdas, para editar)</option>
              </select>
            </Field>
            <Toggle label="Aplicar num vídeo" hint="Gera também o vídeo com a narração." checked={onVideo} onChange={setOnVideo} />
            {onVideo && (
              <div className="grid gap-3">
                <MediaPicker selected={media} onSelect={setMedia} hint="Vídeo que vai receber a voz" />
                <Field label="Como colocar a voz">
                  <select className="field" value={apply.mode} onChange={(e) => setApply({ ...apply, mode: e.target.value })}>
                    <option value="mix">Narrar por cima (o som do vídeo abaixa enquanto a voz fala)</option>
                    <option value="replace">Substituir o áudio do vídeo</option>
                  </select>
                </Field>
                <Range label="Começa em" value={apply.at} min={0} max={Math.max(1, Math.floor(media?.duration ?? 60))} step={0.5} unit=" s" onChange={(v) => setApply({ ...apply, at: v })} />
                {apply.mode === 'mix' && <Range label="Volume do som original enquanto fala" value={apply.original_volume} min={0} max={1} step={0.05} onChange={(v) => setApply({ ...apply, original_volume: v })} />}
                <p className="text-xs text-slate-500">Se a narração passar do fim, o último quadro fica parado até a voz terminar.</p>
              </div>
            )}
            <button className="btn btn-primary" disabled={!text.trim() || job.running} onClick={run}>
              <Wand2 className="h-4 w-4" />Gerar {onVideo ? 'áudio e vídeo' : 'áudio'}
            </button>
          </div>
        </Card>
      </div>
      <ErrorNote error={error} />
      <JobBar job={job.job} />
      {r && (
        <Card title="Pronto" icon={<Check className="h-5 w-5 text-emerald-300" />}>
          <audio controls src={r.audio} className="w-full" />
          <p className="mt-2 text-xs text-slate-500">{r.seconds}s · {voiceLabel(cat, r.voice)} · marcado como voz sintética nos metadados{r.cloned ? ' (voz clonada, com marca-d\'água inaudível)' : ''}</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <DownloadLink href={r.audio}><Download className="h-4 w-4" />Baixar áudio</DownloadLink>
            {r.video && <DownloadLink href={r.video}><Download className="h-4 w-4" />Baixar vídeo</DownloadLink>}
          </div>
          {r.video && <video controls src={r.video} className="mt-4 max-h-[60vh] w-full rounded-xl bg-black" />}
        </Card>
      )}
    </div>
  )
}
