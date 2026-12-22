import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import { BadgeCheck, Captions, Clapperboard, Cloud, ImageIcon, LayoutDashboard, Link2, ListChecks, LogOut, Scissors,
  Share2, Wand, Wrench, SquarePlay, AudioLines, Mic, UserRound, Camera as Instagram, Music2, ThumbsUp, Flame, Crown, FileVideo, Smartphone } from 'lucide-react'
import { api, connectPc, LOGIN_EVENT, runMode, type AuthConfig, type Presets, type User } from './lib/api'
import { useCloudState } from './lib/cloudEngine'
import { ErrorNote } from './components/ui'
import { setCloudUser } from './lib/cloud'
import { LoginPage } from './pages/LoginPage'
import { AdminPage } from './pages/AdminPage'
import { YouTubeStudioPage } from './pages/YouTubeStudioPage'
import { TextToVideoPage } from './pages/TextToVideoPage'
import { SocialPage } from './pages/SocialPage'
import { ThumbnailsPage } from './pages/ThumbnailsPage'
import { AccountsPanel, OAuthNotice, usePlatforms } from './components/Social'
import { CloudPage } from './pages/CloudPage'
import { TutorialButton, TutorialModal, tutorialVisto } from './components/Tutorial'
import { QueuePage } from './pages/QueuePage'
import { askNotify } from './lib/notify'
import { Dashboard } from './pages/Dashboard'
import { CaptionsPage } from './pages/CaptionsPage'
import { ClipsPage } from './pages/ClipsPage'
import { AutoEditPage } from './pages/AutoEditPage'
import { BrandsPage } from './pages/BrandsPage'
import { ClonePage, TtsPage, VoicesPage } from './pages/VoicePages'
// editor no proprio aparelho: carregado so quando aberto (Whisper + WebCodecs sao pesados)
const DevicePage = lazy(() => import('./pages/DevicePage').then((m) => ({ default: m.DevicePage })))

export type Page = 'youtube' | 'text2video' | 'shorts' | 'thumbs' | 'channel' | 'social' | 'instagram' | 'tiktok' | 'facebook' | 'kwai'
  | 'voice' | 'clone' | 'tts' | 'admin' | 'home' | 'clips' | 'captions' | 'autoedit' | 'brands' | 'queue' | 'cloud' | 'device'
type Area = 'create' | 'youtube' | 'social' | 'voice' | 'tools'

const AREAS: { id: Area; label: string; icon: any; color: string }[] = [
  { id: 'create', label: 'Criar', icon: Wand, color: 'text-cyan-300' },
  { id: 'youtube', label: 'YouTube', icon: SquarePlay, color: 'text-red-400' },
  { id: 'social', label: 'Redes Sociais', icon: Share2, color: 'text-fuchsia-300' },
  { id: 'voice', label: 'Voz', icon: Mic, color: 'text-amber-300' },
  { id: 'tools', label: 'Mais', icon: Wrench, color: 'text-slate-300' },
]

const NAV: { id: Page; label: string; short?: string; icon: any; area: Area }[] = [
  { id: 'home', label: 'Início', icon: LayoutDashboard, area: 'create' },
  { id: 'autoedit', label: 'Editar meu vídeo', short: 'Editar', icon: Wand, area: 'create' },
  { id: 'captions', label: 'Legendar vídeo', short: 'Legendar', icon: Captions, area: 'create' },
  { id: 'text2video', label: 'Texto para vídeo', short: 'Texto', icon: FileVideo, area: 'create' },
  { id: 'clips', label: 'Cortes de vídeo longo', short: 'Cortes', icon: Scissors, area: 'create' },
  { id: 'queue', label: 'Fila e prontos', short: 'Fila', icon: ListChecks, area: 'create' },
  { id: 'youtube', label: 'Estúdio', icon: Clapperboard, area: 'youtube' },
  { id: 'shorts', label: 'Shorts', icon: Scissors, area: 'youtube' },
  { id: 'thumbs', label: 'Thumbnails', icon: ImageIcon, area: 'youtube' },
  { id: 'channel', label: 'Canal', icon: Link2, area: 'youtube' },
  { id: 'social', label: 'Todas as redes', icon: Share2, area: 'social' },
  { id: 'instagram', label: 'Instagram', icon: Instagram, area: 'social' },
  { id: 'tiktok', label: 'TikTok', icon: Music2, area: 'social' },
  { id: 'facebook', label: 'Facebook', icon: ThumbsUp, area: 'social' },
  { id: 'kwai', label: 'Kwai', icon: Flame, area: 'social' },
  { id: 'voice', label: 'Vozes da IA', icon: Mic, area: 'voice' },
  { id: 'clone', label: 'Clonar voz', icon: UserRound, area: 'voice' },
  { id: 'tts', label: 'Texto em voz', icon: AudioLines, area: 'voice' },
  { id: 'device', label: 'No aparelho', icon: Smartphone, area: 'tools' },
  { id: 'brands', label: 'Marcas', icon: BadgeCheck, area: 'tools' },
  { id: 'cloud', label: 'Nuvem', icon: Cloud, area: 'tools' },
  { id: 'admin', label: 'Admin', icon: Crown, area: 'tools' },
]
const FIRST: Record<Area, Page> = { create: 'home', youtube: 'youtube', social: 'social', voice: 'voice', tools: 'device' }

const LOCAL_AUTH: AuthConfig = { enabled: false, providers: {}, user: null }
// quem ja entrou uma vez ve "Abrindo sua conta" em vez do formulario enquanto a nuvem liga
const KNOWN = 'clipforge.known'
type Local = null | 'browser' | 'pc-offline'

export default function App() {
  const mode = runMode()
  const [auth, setAuth] = useState<AuthConfig | null>(null)
  // local = sem conta nem motor: o editor do navegador funciona sozinho
  const [local, setLocal] = useState<Local>(null)
  const { state: cloud, retry } = useCloudState(true)
  const accept = useCallback((c: AuthConfig) => {
    setLocal((l) => (l === 'pc-offline' ? null : l)); setAuth(c); setCloudUser(c.enabled, c.user)
    if (c.user) localStorage.setItem(KNOWN, '1'); else if (c.enabled) localStorage.removeItem(KNOWN)
  }, [])
  const loadAuth = useCallback(() => {
    api.authConfig().then(accept).catch(() => {
      if (mode === 'pc') setLocal('pc-offline')
      else if (mode === 'local') setAuth(LOCAL_AUTH)
      else retry()
    })
  }, [accept, mode, retry])
  useEffect(() => { if (cloud === 'ready') loadAuth() }, [cloud, loadAuth])
  useEffect(() => {
    window.addEventListener(LOGIN_EVENT, loadAuth)
    return () => window.removeEventListener(LOGIN_EVENT, loadAuth)
  }, [loadAuth])
  const logged = (user: User) => accept({ ...(auth ?? LOCAL_AUTH), enabled: true, user })
  const browser = () => { location.hash = 'device'; setLocal('browser') }

  if (local) return <Shell auth={LOCAL_AUTH} local={local} onLogin={() => setLocal(null)} onLogout={() => {}} />
  if (mode !== 'cloud' && !auth) return null
  if (auth?.user || (auth && !auth.enabled)) {
    return <Shell auth={auth} onLogout={async () => { await api.logout().catch(() => {}); localStorage.removeItem(KNOWN); loadAuth() }} />
  }
  if (!auth && cloud !== 'off' && localStorage.getItem(KNOWN)) return <Opening onBrowser={browser} />
  return <LoginPage cfg={auth} cloud={cloud} onRetry={retry} onLogged={logged} onBrowser={mode === 'cloud' ? browser : undefined} />
}

function Opening({ onBrowser }: { onBrowser: () => void }) {
  const [slow, setSlow] = useState(false)
  useEffect(() => { const t = setTimeout(() => setSlow(true), 4000); return () => clearTimeout(t) }, [])
  return (
    <div className="relative z-10 grid min-h-full place-items-center p-6 text-center">
      <div className="grid max-w-sm justify-items-center gap-4">
        <img src="/logo.svg" alt="" className="h-16 w-16" />
        <p role="status" className="text-lg font-semibold">Abrindo sua conta...</p>
        {slow && <>
          <p className="text-sm text-slate-400">A nuvem estava descansando e está ligando. Leva até um minuto.</p>
          <button className="btn btn-ghost" onClick={onBrowser}>Editar no navegador enquanto isso</button>
        </>}
      </div>
    </div>
  )
}

/** Depois de entrar pelo link do e-mail: criar a senha evita esperar e-mail da proxima vez. */
function PasswordCard({ userId }: { userId: string }) {
  const key = `clipforge.senha.${userId}`
  const [open, setOpen] = useState(() => !localStorage.getItem(key))
  const [value, setValue] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  if (!open) return null
  const close = () => { localStorage.setItem(key, '1'); setOpen(false) }
  async function save(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setError(null)
    try { await api.setPassword(value); localStorage.setItem(key, '1'); setSaved(true) }
    catch (err: any) { setError(err.message) } finally { setBusy(false) }
  }
  return (
    <div className="mb-5 rounded-xl border border-cyan-400/25 bg-cyan-950/20 px-4 py-3 text-sm text-slate-300">
      {saved ? (
        <div className="flex items-center justify-between gap-3"><p>Senha criada. Da próxima vez, entre com seu e-mail e ela.</p><button className="btn btn-ghost !py-1" onClick={close}>Fechar</button></div>
      ) : (
        <form onSubmit={save} className="flex flex-wrap items-center gap-2">
          <p className="mr-auto min-w-56 flex-1"><b className="text-slate-100">Crie uma senha</b> para entrar direto, sem esperar o link por e-mail.</p>
          <input className="field !w-52" type="password" aria-label="Nova senha" autoComplete="new-password" minLength={8} maxLength={72} required
            placeholder="8 caracteres ou mais" value={value} onChange={(e) => setValue(e.target.value)} />
          <button className="btn btn-primary" disabled={busy}>Salvar senha</button>
          <button type="button" className="btn btn-ghost" onClick={close}>Já tenho</button>
        </form>
      )}
      <ErrorNote error={error} />
    </div>
  )
}

function Shell({ auth, onLogout, onLogin = () => {}, local = null }: { auth: AuthConfig; onLogout: () => void; onLogin?: () => void; local?: Local }) {
  const [page, setPage] = useState<Page>(() => {
    if (local) return 'device'
    const h = location.hash.slice(1) as Page
    return NAV.some((n) => n.id === h) ? h : 'home'
  })
  const area = NAV.find((n) => n.id === page)?.area ?? 'create'
  const [deviceMode, setDeviceMode] = useState<'clips' | 'captions' | 'silence'>('clips')
  const isAdmin = auth.user?.role === 'admin'
  const nav = NAV.filter((n) => n.area === area && (n.id !== 'admin' || isAdmin) && (!local || n.id !== 'queue'))
  const { platforms, load: reloadAccounts } = usePlatforms(!local)
  const [presets, setPresets] = useState<Presets | null>(null)
  const [offline, setOffline] = useState(false)

  const [busy, setBusy] = useState<{ n: number; pct: number }>({ n: 0, pct: 0 })
  // tutorial: abre sozinho na 1a entrada (depois do login) e fica no botao Tutorial do menu
  const [tutorial, setTutorial] = useState<'primeira' | 'ajuda' | null>(() => (local || tutorialVisto(auth.user?.id) ? null : 'primeira'))

  useEffect(() => { location.hash = page }, [page])
  // botao Voltar do navegador (e do celular)
  useEffect(() => {
    const back = () => { const h = location.hash.slice(1) as Page; if (NAV.some((n) => n.id === h)) setPage(h) }
    window.addEventListener('hashchange', back)
    return () => window.removeEventListener('hashchange', back)
  }, [])
  // permissao de notificacao no primeiro clique (o navegador exige um gesto do usuario)
  useEffect(() => {
    const once = () => askNotify()
    document.addEventListener('click', once, { once: true })
    return () => document.removeEventListener('click', once)
  }, [])
  // contador de jobs ativos no menu e progresso no titulo da aba
  useEffect(() => {
    if (!presets || local) return
    let alive = true
    let t: ReturnType<typeof setTimeout>
    const poll = () => api.jobs().then((js) => {
      const act = js.filter((j) => j.status === 'queued' || j.status === 'running')
      const run = act.find((j) => j.status === 'running')
      if (alive) setBusy({ n: act.length, pct: run ? Math.round(run.progress * 100) : 0 })
    }).catch(() => {}).finally(() => { if (alive) t = setTimeout(poll, 3000) })
    poll()
    return () => { alive = false; clearTimeout(t) }
  }, [presets])
  useEffect(() => { document.title = busy.n ? `(${busy.pct}%) ClipForge` : 'ClipForge' }, [busy])
  // tenta falar com o motor local; se estiver fechado, tenta de novo a cada 4 s
  useEffect(() => {
    if (presets || local) return
    let alive = true
    const tryLoad = () => api.presets().then((p) => { if (alive) { setPresets(p); setOffline(false) } })
      .catch(() => { if (alive) { setOffline(true); timer = setTimeout(tryLoad, 4000) } })
    let timer = setTimeout(tryLoad, 0)
    return () => { alive = false; clearTimeout(timer) }
  }, [presets])

  return (
    <div className="relative z-10 flex min-h-full">
      <aside className="glass sticky top-4 m-4 hidden h-[calc(100vh-2rem)] md:flex w-20 shrink-0 flex-col items-center gap-2 py-5 lg:w-56 lg:items-stretch lg:px-3">
        <div className="mb-6 flex items-center gap-3 px-2">
          <img src="/logo.svg" className="h-10 w-10" />
          <div className="hidden lg:block">
            <p className="font-hud text-2xl leading-none tracking-widest neon-text">CLIPFORGE</p>
            <p className="text-[10px] uppercase tracking-[.18em] text-slate-500">pós-produção</p>
          </div>
        </div>
        {<div className="mb-3 grid gap-1 rounded-xl bg-slate-950/50 p-1">
          {AREAS.map((a) => (
            <button key={a.id} onClick={() => setPage(FIRST[a.id])} title={a.label}
              className={`flex items-center justify-center gap-2 rounded-lg px-2 py-2 text-xs font-semibold uppercase tracking-wider transition lg:justify-start
                ${area === a.id ? 'bg-white/10 text-white' : 'text-slate-500 hover:text-slate-300'}`}>
              <a.icon className={`h-4 w-4 shrink-0 ${area === a.id ? a.color : ''}`} /><span className="hidden lg:inline">{a.label}</span>
            </button>
          ))}
        </div>}
        {nav.map((n) => (
          <button key={n.id} onClick={() => setPage(n.id)} title={n.label}
            className={`flex items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium transition
              ${page === n.id ? 'bg-gradient-to-r from-cyan-400/20 to-fuchsia-500/10 text-cyan-100 shadow-[inset_2px_0_0_#22d3ee]' : 'text-slate-400 hover:bg-white/5 hover:text-slate-200'}`}>
            <span className="relative">
              <n.icon className="h-5 w-5 shrink-0" />
              {n.id === 'queue' && busy.n > 0 && <span className="absolute -right-2 -top-2 grid h-4 min-w-4 place-items-center rounded-full bg-fuchsia-500 px-1 text-[10px] font-bold text-white">{busy.n}</span>}
            </span>
            <span className="hidden text-left lg:inline">{n.label}</span>
          </button>
        ))}
        <div className="mt-auto grid gap-2">
          <TutorialButton onClick={() => setTutorial('ajuda')} />
          {auth.user && (
            <div className="flex items-center gap-2 rounded-xl bg-slate-950/50 p-2">
              {auth.user.avatar ? <img src={auth.user.avatar} referrerPolicy="no-referrer" className="h-8 w-8 rounded-full" />
                : <span className="grid h-8 w-8 place-items-center rounded-full bg-cyan-400/20 text-sm font-bold text-cyan-100">{auth.user.name.slice(0, 1).toUpperCase()}</span>}
              <span className="hidden min-w-0 flex-1 lg:block" title={auth.user.email ?? auth.user.phone ?? ''}>
                <span className="block truncate text-xs text-slate-300">{auth.user.name}</span>
                {isAdmin && <span className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-amber-300"><Crown className="h-3 w-3" />Admin</span>}
              </span>
              <button title="Sair" className="text-slate-500 hover:text-rose-300" onClick={onLogout}><LogOut className="h-4 w-4" /></button>
            </div>
          )}
          <div className="hidden px-2 text-[10px] uppercase tracking-widest text-slate-600 lg:block">{local ? 'v0.8 · no navegador' : auth.cloud ? 'v0.8 · na nuvem' : 'v0.8 · no PC'}</div>
        </div>
      </aside>
      <main className="min-w-0 flex-1 p-3 pb-24 md:p-4 md:pb-4 md:pl-0">
        <header className="mb-5 flex items-end justify-between">
          <div>
            <p className="label">{AREAS.find((a) => a.id === area)?.label}</p>
            <h1 className="font-hud text-3xl tracking-wider md:text-4xl">{NAV.find((n) => n.id === page)?.label}</h1>
          </div>
          <div className="scan hidden h-px w-1/3 md:block" />
          <div className="md:hidden"><TutorialButton compact onClick={() => setTutorial('ajuda')} /></div>
        </header>
        {tutorial && <TutorialModal userId={auth.user?.id} primeiraVez={tutorial === 'primeira'} onClose={() => setTutorial(null)} />}
        {local && <BrowserMode offline={local === 'pc-offline'} onLogin={onLogin} />}
        {auth.cloud && auth.user && <PasswordCard userId={auth.user.id} />}
        {!local && offline && page !== 'cloud' && page !== 'device' && <EngineOffline go={() => setPage('device')} />}
        <OAuthNotice />
        {local && page !== 'device' ? <NeedsAccount page={page} onLogin={onLogin} open={(m) => { setDeviceMode(m); setPage('device') }} /> : <>
        {page === 'youtube' && <YouTubeStudioPage platforms={platforms} presets={presets} />}
        {page === 'text2video' && <TextToVideoPage platforms={platforms} />}
        {page === 'shorts' && <SocialPage platforms={platforms} reload={reloadAccounts} fixed={['youtube']} />}
        {page === 'thumbs' && <ThumbnailsPage />}
        {page === 'channel' && <AccountsPanel only={['youtube']} title="Canal do YouTube" platforms={platforms} reload={reloadAccounts} />}
        {page === 'social' && <SocialPage platforms={platforms} reload={reloadAccounts} />}
        {(['instagram', 'tiktok', 'facebook', 'kwai'] as const).map((net) => page === net && (
          <SocialPage key={net} platforms={platforms} reload={reloadAccounts} fixed={[net]} />
        ))}
        {page === 'voice' && <VoicesPage />}
        {page === 'clone' && <ClonePage />}
        {page === 'tts' && <TtsPage />}
        {page === 'home' && <Dashboard go={setPage} />}
        {page === 'device' && <Suspense fallback={<p className="text-sm text-slate-400">Carregando o editor...</p>}><DevicePage key={deviceMode} initial={deviceMode} /></Suspense>}
        {page === 'clips' && <ClipsPage presets={presets} />}
        {page === 'captions' && <CaptionsPage presets={presets} />}
        {page === 'autoedit' && <AutoEditPage presets={presets} />}
        {page === 'brands' && <BrandsPage />}
        {page === 'queue' && <QueuePage go={setPage} />}
        {page === 'admin' && isAdmin && <AdminPage />}
        {page === 'cloud' && <CloudPage enabled={auth.enabled} user={auth.user} />}
        </>}
      </main>
      {/* celular: menu fixo embaixo */}
      <nav className="glass !fixed !bg-slate-950/90 backdrop-blur-xl inset-x-2 bottom-2 z-20 flex justify-around px-1 py-1.5 md:hidden">
        <button onClick={() => setPage(FIRST[AREAS[(AREAS.findIndex((a) => a.id === area) + 1) % AREAS.length].id])}
          className="flex flex-col items-center gap-0.5 rounded-lg px-2 py-1.5 text-[10px] text-slate-300">
          {(() => { const A = AREAS.find((a) => a.id === area)!; return <><A.icon className={`h-5 w-5 ${A.color}`} />Área</> })()}
        </button>
        {nav.map((n) => (
          <button key={n.id} onClick={() => setPage(n.id)}
            className={`relative flex flex-1 flex-col items-center gap-0.5 rounded-lg py-1.5 text-[10px] ${page === n.id ? 'bg-cyan-400/15 text-cyan-100' : 'text-slate-400'}`}>
            <n.icon className="h-5 w-5" />{n.short ?? n.label}
            {n.id === 'queue' && busy.n > 0 && <span className="absolute right-2 top-0 h-2 w-2 rounded-full bg-fuchsia-500" />}
          </button>
        ))}
      </nav>
    </div>
  )
}

// o que cada modulo completo tem de parecido no navegador, sem conta
const IN_BROWSER: Partial<Record<Page, { mode: 'clips' | 'captions' | 'silence'; label: string }>> = {
  clips: { mode: 'clips', label: 'Cortes virais no navegador' },
  shorts: { mode: 'clips', label: 'Cortes virais no navegador' },
  social: { mode: 'clips', label: 'Cortes virais no navegador' },
  captions: { mode: 'captions', label: 'Legendar no navegador' },
  autoedit: { mode: 'silence', label: 'Tirar silêncios no navegador' },
}

function NeedsAccount({ page, open, onLogin }: { page: Page; open: (m: 'clips' | 'captions' | 'silence') => void; onLogin: () => void }) {
  const alt = IN_BROWSER[page]
  return (
    <div className="glass max-w-2xl p-6 text-sm text-slate-300">
      <p className="text-lg font-semibold text-slate-100">Entre na sua conta para usar {NAV.find((n) => n.id === page)?.label}</p>
      <p className="mt-2">Este módulo usa a versão completa do ClipForge. Sem conta, você corta, legenda e tira silêncios aqui mesmo no navegador.</p>
      <div className="mt-5 flex flex-wrap gap-2">
        <button className="btn btn-primary" onClick={onLogin}>Entrar</button>
        <button className="btn btn-ghost" onClick={() => open(alt?.mode ?? 'clips')}>{alt?.label ?? 'Abrir o editor do navegador'}</button>
      </div>
    </div>
  )
}

/** Aviso do modo navegador: tudo roda neste aparelho, sem conta. */
function BrowserMode({ offline, onLogin }: { offline: boolean; onLogin: () => void }) {
  return (
    <div className="mb-5 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-cyan-400/25 bg-cyan-950/20 px-4 py-3 text-sm text-slate-300">
      <p className="min-w-56 flex-1">{offline
        ? <><b className="text-amber-200">O ClipForge do PC não respondeu.</b> Abra o app no PC e tente de novo, ou use a nuvem.</>
        : <><b className="text-slate-100">Sem conta.</b> Os vídeos são editados e salvos neste aparelho.</>}</p>
      {offline && <button className="btn btn-ghost !py-1" onClick={() => location.reload()}>Tentar de novo</button>}
      {offline
        ? <button className="btn btn-primary !py-1" onClick={() => connectPc(false)}>Usar a nuvem</button>
        : <button className="btn btn-primary !py-1" onClick={onLogin}>Entrar</button>}
    </div>
  )
}

function EngineOffline({ go }: { go: () => void }) {
  const cloud = runMode() === 'cloud'
  return (
    <div className="mb-5 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-400/30 bg-amber-950/30 px-4 py-3 text-sm text-amber-100">
      <p className="min-w-56 flex-1"><b>{cloud ? 'A nuvem está religando.' : 'O ClipForge do PC não está respondendo.'}</b>{' '}
        {cloud ? 'Esta página volta sozinha em até um minuto.' : 'Abra o app no PC. Esta página conecta sozinha.'}</p>
      <button className="btn btn-ghost !py-1" onClick={go}>Editar neste aparelho</button>
    </div>
  )
}
