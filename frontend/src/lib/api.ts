export type Word = { w: string; s: number; e: number; emph?: boolean }
export type Block = { s: number; e: number; words: Word[] }
export type Style = Record<string, any>
export type Captions = { style: Style; blocks: Block[] }

export type Media = {
  id: string; name: string; url: string; thumb: string | null; duration: number
  width: number; height: number; fps: number; has_audio: boolean; has_transcript: boolean
}

export type Job = {
  id: string; kind: string; status: 'queued' | 'running' | 'done' | 'error' | 'canceled'
  progress: number; message: string; params: any; result: any; error: string | null
  created_at: number
}

export type Presets = {
  default_style: Style; presets: Record<string, Style>; fonts: string[]; luts: string[]
  autoedit_defaults: Record<string, any>; whisper_models: string[]; default_model?: string
}

// O app instalado no PC abre o site com ?pc=1&engine=http://127.0.0.1:PORTA. Fica aqui (e nao no App)
// porque o endereco do motor precisa estar decidido antes do primeiro pedido.
const USE_PC = 'clipforge.usePc'
;(() => {
  if (typeof location === 'undefined') return
  const q = new URLSearchParams(location.search)
  if (!q.has('pc')) return
  if (q.get('engine')) setEngineBase(q.get('engine')!)
  if (q.get('pc') === '0') localStorage.removeItem(USE_PC); else localStorage.setItem(USE_PC, '1')
  history.replaceState(null, '', location.pathname + location.hash)
})()

/** Onde o processamento roda: 'cloud' = site publicado, 'pc' = site publicado usando o motor do PC,
 *  'local' = pagina aberta direto no motor (127.0.0.1, rede de casa ou Vite). */
export const runMode = (): 'cloud' | 'pc' | 'local' =>
  location.protocol === 'http:' ? 'local' : localStorage.getItem(USE_PC) === '1' ? 'pc' : 'cloud'
export function connectPc(on: boolean) {
  if (on) localStorage.setItem(USE_PC, '1'); else localStorage.removeItem(USE_PC)
  location.reload()
}

/** Endereco do motor. Vazio = mesma origem: no PC o proprio motor serve a pagina; no site publicado a
 *  Vercel repassa /api, /auth, /accounts e /files para a nuvem (vercel.json). */
export function engineBase(): string {
  if (runMode() !== 'pc') return ''
  const saved = localStorage.getItem('clipforge.engine')
  return (saved || import.meta.env.VITE_ENGINE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
}
export function setEngineBase(url: string) {
  localStorage.setItem('clipforge.engine', url.trim())
}
export const engine = (path: string) => (path.startsWith('/') ? engineBase() + path : path)

/** Site publicado (Vercel, https) falando com o motor do PC: o login e o cookie do motor, que so vai
 *  junto se o pedido usar credentials: 'include'. Vale para todo fetch que for para o motor. */
export const remoteEngine = () => engineBase() !== ''
if (typeof window !== 'undefined' && remoteEngine()) {
  const nativeFetch = window.fetch.bind(window)
  window.fetch = (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
    return url.startsWith(engineBase()) ? nativeFetch(input, { ...init, credentials: 'include' }) : nativeFetch(input, init)
  }
}

/** O backend devolve caminhos relativos (/files/...); aqui viram absolutos para o motor local. */
function absolutize<T>(data: T): T {
  if (typeof data === 'string') return (/^\/(files|api)\//.test(data) ? engine(data) : data) as T
  if (Array.isArray(data)) return data.map(absolutize) as T
  if (data && typeof data === 'object') {
    return Object.fromEntries(Object.entries(data).map(([k, v]) => [k, absolutize(v)])) as T
  }
  return data
}

export type User = { id: string; role: 'admin' | 'user'; features: Record<string, any>; name: string; email: string | null; phone: string | null; avatar: string | null; provider: string | null }
export type AuthConfig = { enabled: boolean; providers: Record<string, boolean>; user: User | null; cloud?: boolean }

/** Sessao expirada ou login exigido: o App mostra a tela de login. */
export const LOGIN_EVENT = 'clipforge:login'

async function req<T>(method: string, url: string, body?: unknown): Promise<T> {
  const res = await fetch(engine(url), {
    method,
    // o login e um cookie httpOnly do proprio motor: o JavaScript nunca ve token nenhum
    credentials: remoteEngine() ? 'include' : 'same-origin',
    headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  if (res.status === 401 && !url.startsWith('/auth/')) window.dispatchEvent(new Event(LOGIN_EVENT))
  if (!res.ok) {
    let msg = res.statusText
    try { msg = (await res.json()).detail ?? msg } catch { /* sem json */ }
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg))
  }
  return absolutize(await res.json())
}

export const api = {
  health: () => req<any>('GET', '/api/health'),
  lan: () => req<{ enabled: boolean; ip: string; port: number; key: string; url: string | null; qr_svg: string | null }>('GET', '/api/lan'),
  presets: () => req<Presets>('GET', '/api/presets'),
  media: () => req<Media[]>('GET', '/api/media'),
  getMedia: (id: string) => req<Media>('GET', `/api/media/${id}`),
  deleteMedia: (id: string) => req('DELETE', `/api/media/${id}`),
  jobs: () => req<Job[]>('GET', '/api/jobs'),
  zipUrl: (id: string) => engine(`/api/jobs/${id}/zip`),
  job: (id: string) => req<Job>('GET', `/api/jobs/${id}`),
  cancel: (id: string) => req('POST', `/api/jobs/${id}/cancel`),
  transcribe: (media_id: string, model?: string, initial_prompt?: string, style?: Style, force = false, render = false) =>
    req<Job>('POST', '/api/captions/transcribe', { media_id, model, initial_prompt, style, force, render }),
  captions: (id: string) => req<Captions>('GET', `/api/captions/${id}`),
  saveCaptions: (id: string, c: Captions) => req<Captions>('PUT', `/api/captions/${id}`, c),
  regroup: (id: string, style: Style) => req<Captions>('POST', `/api/captions/${id}/regroup`, { style }),
  renderCaptions: (media_id: string, c: Captions) =>
    req<Job>('POST', '/api/captions/render', { media_id, blocks: c.blocks, style: c.style }),
  runClips: (body: any) => req<Job>('POST', '/api/clips/run', body),
  renderClip: (body: any) => req<Job>('POST', '/api/clips/render', body),
  /** Diretor de Edicao: planeja as cenas de um trecho sem renderizar (lista editavel). */
  planScenes: (body: any) => req<{ timeline: any; scenes: any[] }>('POST', '/api/director/plan', body),
  runAutoEdit: (media_id: string, options: any, model?: string) =>
    req<Job>('POST', '/api/autoedit/run', { media_id, options, model }),

  // conta
  authConfig: () => req<AuthConfig>('GET', '/auth/config'),
  sendCode: (target: { phone?: string; email?: string }) =>
    req<{ ok: boolean; sent_to: string; link?: boolean }>('POST', `/auth/otp?next=${encodeURIComponent('/' + location.hash)}`, target),
  verifyCode: (target: { phone?: string; email?: string }, code: string) =>
    req<{ ok: boolean; user: User }>('POST', '/auth/verify', { ...target, code }),
  passwordLogin: (email: string, password: string) =>
    req<{ ok: boolean; user: User }>('POST', '/auth/password', { email, password }),
  setPassword: (password: string) => req<{ ok: boolean }>('PUT', '/auth/password', { password }),
  logout: () => req('POST', '/auth/logout'),
  loginUrl: (provider: string) => engine(`/auth/login/${provider}?next=${encodeURIComponent('/' + location.hash)}`),

  adminOverview: () => req<any>('GET', '/api/admin/overview'),
  adminRevoke: (id: string) => req('POST', `/api/admin/sessions/${id}/revoke`),

  // redes e YouTube
  accounts: () => req<{ platforms: Platform[] }>('GET', '/api/accounts'),
  connectUrl: (platform: string, popup = false) => engine(`/accounts/connect/${platform}${popup ? '?popup=1' : ''}`),
  oauthApps: () => req<{ apps: OAuthApp[]; can_edit: boolean }>('GET', '/api/accounts/apps'),
  saveOAuthApp: (provider: string, client_id: string, client_secret: string) =>
    req<{ ok: boolean; configured: boolean }>('PUT', `/api/accounts/apps/${provider}`, { client_id, client_secret }),
  deleteOAuthApp: (provider: string) => req('DELETE', `/api/accounts/apps/${provider}`),
  disconnect: (id: string) => req('DELETE', `/api/accounts/${id}`),
  brollInfo: () => req<BrollInfo>('GET', '/api/broll'),
  youtubeOptions: () => req<YoutubeOptions>('GET', '/api/youtube/options'),
  youtubeEdit: (body: any) => req<Job>('POST', '/api/youtube/edit', body),
  thumbnails: (body: any) => req<Job>('POST', '/api/youtube/thumbnail', body),
  narration: (body: any) => req<Job>('POST', '/api/youtube/narration', body),
  // voz
  voiceCatalog: () => req<VoiceCatalog>('GET', '/api/voice/catalog'),
  voiceSettings: (body: Partial<VoiceSettings>) => req<VoiceSettings>('PUT', '/api/voice/settings', body),
  voicePreview: (body: any) => req<{ audio?: string; job?: Job }>('POST', '/api/voice/preview', body),
  voiceTts: (body: any) => req<Job>('POST', '/api/voice/tts', body),
  voiceCloneInstall: () => req<Job>('POST', '/api/voice/clone/install'),
  voiceDelete: (id: string) => req('DELETE', `/api/voice/profiles/${id}`),
  voiceConsent: (id: string) => req<any>('GET', `/api/voice/profiles/${id}/consent`),
  voiceSampleUrl: (id: string) => engine(`/api/voice/profiles/${id}/sample`),
  // texto para video
  t2vOptions: () => req<T2VOptions>('GET', '/api/t2v/options'),
  t2vScript: (body: { text: string; tone: string; seconds: number }) => req<Job>('POST', '/api/t2v/script', body),
  t2vDraw: (id: string, sid: string, prompt?: string) => req<Job>('POST', `/api/t2v/projects/${id}/scenes/${sid}/draw`, { prompt }),
  t2vPlan: (body: any) => req<Job>('POST', '/api/t2v/plan', body),
  t2vProjects: () => req<T2VProjectItem[]>('GET', '/api/t2v/projects'),
  t2vProject: (id: string) => req<T2VProject>('GET', `/api/t2v/projects/${id}`),
  t2vSave: (id: string, body: any) => req<T2VProject>('PUT', `/api/t2v/projects/${id}`, body),
  t2vDelete: (id: string) => req('DELETE', `/api/t2v/projects/${id}`),
  t2vNarrate: (id: string) => req<Job>('POST', `/api/t2v/projects/${id}/narrate`),
  t2vRender: (id: string) => req<Job>('POST', `/api/t2v/projects/${id}/render`),
  t2vSearch: (q: string, provider: string, format: string, q_en = '') =>
    req<{ results: T2VCandidate[] }>('GET', `/api/t2v/search?${new URLSearchParams({ q, provider, format, q_en })}`),
  t2vPick: (id: string, sid: string, body: { candidate?: T2VCandidate; provider?: 'icon' | 'ai'; prompt?: string }) =>
    req<T2VProject>('POST', `/api/t2v/projects/${id}/scenes/${sid}/image`, body),
  networks: () => req<Record<string, Network>>('GET', '/api/social/networks'),
  socialRun: (body: any) => req<Job>('POST', '/api/social/run', body),
  publish: (body: { account_id: string; video: string; meta: any }) => req<Job>('POST', '/api/publish', body),

  // nuvem (o backend fala com o Supabase em nome do usuario)
  cloudList: () => req<any[]>('GET', '/api/cloud/renders'),
  cloudAdd: (r: any) => req<any>('POST', '/api/cloud/renders', r),
  cloudDelete: (id: string) => req('DELETE', `/api/cloud/renders/${id}`),
  cloudUpload: (id: string) => req<{ storage_path: string }>('POST', `/api/cloud/renders/${id}/upload`),
  cloudLink: (id: string) => req<{ url: string }>('POST', `/api/cloud/renders/${id}/link`),
}

export type Account = { id: string; platform: string; account_id: string; name: string; avatar: string | null; extra: any }
export type Platform = { id: string; label: string; publish: boolean; help: string; provider: string | null
  configured: boolean; redirect_uri: string | null; accounts: Account[] }
export type OAuthApp = { id: string; label: string; id_label: string; secret_label: string
  links: { label: string; url: string }[]; steps: string[]; configured: boolean; source: 'env' | 'tela' | null
  client_id_hint: string; redirect_uri: string }
export type Network = { label: string; max_dur: number; ideal: [number, number]; tip: string }
export type StyleInfo = { label: string; emoji: string; description: string; voice: string
  sfx: { zoom: string[]; cut: string[]; intro: string | null; density: number; volume: number }
  music: { mood: string; volume: number; duck: number }; broll?: boolean }
export type BrollInfo = { topics: Record<string, { label: string; color: string; sfx: string[]; folder: string }>
  library: number; library_videos: number; folder: string; pexels: boolean; local_ai?: LocalAI }
export type BrollEvent = { t: number; e: number; topic: string; topic_label: string; label: string; word: string
  phrase: string; kind: string; display?: string; source?: string; asset_name?: string; credit?: string
  sfx?: string; motion?: string }
export type YoutubeOptions = { styles: Record<string, StyleInfo>; voices: Record<string, string>; sfx: string[]
  music: string[]; tts_voices: Record<string, string>; tts_default?: string
  broll: BrollInfo }

export type VoiceInfo = { id: string; engine: 'piper' | 'edge'; label: string; gender: string; desc: string
  offline: boolean; downloaded: boolean }
export type VoiceProfile = { id: string; ref: string; name: string; created_at: number; seconds: number
  consent: { kind: 'own' | 'authorized'; speaker_name: string; confirmed_at: string; id: string } }
export type VoiceSettings = { default_voice: string; rate: number; pitch: number; exaggeration: number }
export type VoiceCatalog = { voices: VoiceInfo[]; profiles: VoiceProfile[]; settings: VoiceSettings
  clone: { installed: boolean; model_downloaded: boolean; running: boolean; loaded: boolean; engine: string }
  consent: { texts: Record<'own' | 'authorized', string>; rules: string; min_seconds: number; max_seconds: number }
  preview_text: string; max_text: number }

/** Envia a amostra de voz (arquivo ou gravacao) com a declaracao de consentimento. */
export type T2VImage = { file: string; kind: 'image' | 'video' | 'card'; source: string; credit?: string; url?: string }
export type T2VScene = {
  id: string; type: string; start: number; end: number; text: string; keyword: string; query: string; query_en?: string
  data: any; zoom: string; kenburns: string; transition: string; enabled: boolean; reason?: string; prompt?: string
  image: T2VImage | null; audio?: { file: string; seconds: number; url?: string } | null; stale?: boolean
}
export type T2VProject = {
  id: string; title: string; format: '9:16' | '16:9'; mode: 'tts' | 'upload'; template: string | null; theme: any
  intensity: string; voice: { ref: string; rate: number; pitch: number }; images: { provider: string }
  music: any; sfx: any; scenes: T2VScene[]; audio: any; notes?: string[]; planner?: string; input: any
  last_render?: { video: string } | null
}
export type T2VProjectItem = { id: string; title: string; format: string; scenes: number; updated_at: number; thumb: string | null; last_video: string | null }
export type T2VCandidate = { provider: string; id: string; thumb: string; url: string; kind: string; credit: string }
/** IA que roda no proprio computador: baixada no primeiro uso. */
export type LocalAI = Record<'text' | 'image', { installed: boolean; problem: string | null; size_gb: number }>
export type T2VOptions = {
  voices: Record<string, string>; default_voice: string
  templates: { id: string; name: string; niche: string; accent: string; font: string; description: string; dark_grid: boolean }[]
  images: { local: number; pexels: boolean; pixabay: boolean; openverse: boolean; ai: boolean; media_dirs: string[] }
  ai: { enabled: boolean; kind: string | null }; music: string[]; local_ai: LocalAI
  tones: Record<string, { label: string; music: string; style: string }>; styles: Record<string, string>
  lengths: Record<string, string>; moods: Record<string, string>
  types: Record<string, string>; kenburns: Record<string, string>; transitions: Record<string, string>
  intensities: string[]; formats: string[]
}

/** Upload de arquivo para o motor (multipart) devolvendo o JSON. */
export async function uploadTo<T>(url: string, file: File): Promise<T> {
  const fd = new FormData()
  fd.append('file', file)
  const res = await fetch(engine(url), { method: 'POST', body: fd, credentials: remoteEngine() ? 'include' : 'same-origin' })
  if (!res.ok) {
    let msg = res.statusText
    try { msg = (await res.json()).detail ?? msg } catch { /* sem json */ }
    throw new Error(String(msg))
  }
  return absolutize(await res.json())
}

export async function uploadVoiceSample(file: Blob, filename: string, fields: Record<string, string>): Promise<VoiceProfile> {
  const fd = new FormData()
  fd.append('file', file, filename)
  for (const [k, v] of Object.entries(fields)) fd.append(k, v)
  const res = await fetch(engine('/api/voice/profiles'), { method: 'POST', body: fd, credentials: remoteEngine() ? 'include' : 'same-origin' })
  if (res.status === 401) window.dispatchEvent(new Event(LOGIN_EVENT))
  if (!res.ok) {
    let msg = res.statusText
    try { msg = (await res.json()).detail ?? msg } catch { /* sem json */ }
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg))
  }
  return res.json()
}

/** Nuvem: envia em partes pequenas (limite da Vercel) e repete a parte se a internet falhar. */
async function uploadInChunks(file: File, onProgress: (p: number) => void): Promise<Media> {
  const info = { name: file.name || 'video.mp4', size: file.size }
  const { id, chunk } = await req<{ id: string; chunk: number }>('POST', '/api/uploads', info)
  let offset = 0
  let fails = 0
  while (offset < file.size) {
    try {
      const res = await fetch(`/api/uploads/${id}?offset=${offset}`, {
        method: 'PUT', body: file.slice(offset, offset + chunk), headers: { 'Content-Type': 'application/octet-stream' } })
      if (res.status === 401) { window.dispatchEvent(new Event(LOGIN_EVENT)); fails = 99 }
      if (res.status === 404 || res.status === 413) fails = 99
      if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail || 'Falha no envio')
      offset = (await res.json()).received
      fails = 0
      onProgress(Math.min(0.99, offset / file.size))
    } catch (e) {
      if (++fails > 5) throw e instanceof TypeError ? new Error('A internet caiu durante o envio. Tente de novo.') : e
      await new Promise((r) => setTimeout(r, 1000 * 2 ** fails))
    }
  }
  const media = await req<Media>('POST', `/api/uploads/${id}/finish`, info)
  onProgress(1)
  return media
}

export function upload(file: File, onProgress: (p: number) => void): Promise<Media> {
  if (runMode() === 'cloud') return uploadInChunks(file, onProgress)
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    const fd = new FormData()
    fd.append('file', file)
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total)
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) resolve(absolutize(JSON.parse(xhr.responseText)))
      else {
        let msg = xhr.statusText
        try { msg = JSON.parse(xhr.responseText).detail } catch { /* */ }
        reject(new Error(msg || 'Falha no upload'))
      }
    }
    xhr.onerror = () => reject(new Error('Falha de rede no upload'))
    xhr.open('POST', engine('/api/media/upload'))
    xhr.withCredentials = remoteEngine()
    xhr.send(fd)
  })
}

export const fmtTime = (t: number) => {
  if (!isFinite(t)) return '0:00'
  const m = Math.floor(t / 60)
  const s = t - m * 60
  return `${m}:${s.toFixed(1).padStart(4, '0')}`
}
