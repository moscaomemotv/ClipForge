import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import { BadgeCheck, Captions, Clapperboard, Cloud, ImageIcon, LayoutDashboard, Link2, ListChecks, LogOut, Scissors,
  Share2, Wand, Wrench, SquarePlay, AudioLines, Mic, UserRound, Camera as Instagram, Music2, ThumbsUp, Flame, Crown, FileVideo, Smartphone } from 'lucide-react'
import { api, engineBase, LOGIN_EVENT, setEngineBase, type AuthConfig, type Presets } from './lib/api'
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
type Area = 'youtube' | 'social' | 'voice' | 'tools'

const AREAS: { id: Area; label: string; icon: any; color: string }[] = [
  { id: 'youtube', label: 'YouTube', icon: SquarePlay, color: 'text-red-400' },
  { id: 'social', label: 'Redes Sociais', icon: Share2, color: 'text-fuchsia-300' },
  { id: 'voice', label: 'Voz', icon: Mic, color: 'text-amber-300' },
  { id: 'tools', label: 'Ferramentas', icon: Wrench, color: 'text-cyan-300' },
]

const NAV: { id: Page; label: string; icon: any; area: Area }[] = [
  { id: 'youtube', label: 'Estúdio', icon: Clapperboard, area: 'youtube' },
  { id: 'text2video', label: 'Texto para Vídeo', icon: FileVideo, area: 'youtube' },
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
  { id: 'home', label: 'Painel', icon: LayoutDashboard, area: 'tools' },
  { id: 'device', label: 'No aparelho', icon: Smartphone, area: 'tools' },
  { id: 'clips', label: 'Cortes', icon: Scissors, area: 'tools' },
  { id: 'captions', label: 'Legendas', icon: Captions, area: 'tools' },
  { id: 'autoedit', label: 'Auto-Editor', icon: Wand, area: 'tools' },
  { id: 'brands', label: 'Marcas', icon: BadgeCheck, area: 'tools' },
  { id: 'queue', label: 'Fila', icon: ListChecks, area: 'tools' },
  { id: 'cloud', label: 'Nuvem', icon: Cloud, area: 'tools' },
  { id: 'admin', label: 'Admin', icon: Crown, area: 'tools' },
]
const FIRST: Record<Area, Page> = { youtube: 'youtube', social: 'social', voice: 'voice', tools: 'home' }

export default function App() {
  const [auth, setAuth] = useState<AuthConfig | null>(null)
  // Site publicado (Vercel) sem resposta do motor: NAO da para saber se o login esta ligado,
  // entao mostra a tela de conexao em vez de abrir o app como se fosse "sem login".
  const [unreachable, setUnreachable] = useState(false)
  const [deviceOnly, setDeviceOnly] = useState(false)
  const loadAuth = useCallback(() => api.authConfig().then((c) => { setUnreachable(false); setAuth(c); setCloudUser(c.enabled, c.user) })
    .catch(() => {
      if (engineBase() !== '') { setUnreachable(true); setAuth(null) }
      else setAuth({ enabled: false, providers: {}, user: null })
    }), [])
  useEffect(() => { loadAuth() }, [loadAuth])
  useEffect(() => {
    if (!unreachable) return
    const t = setInterval(loadAuth, 3000)
    return () => clearInterval(t)
  }, [unreachable, loadAuth])
  useEffect(() => {
    window.addEventListener(LOGIN_EVENT, loadAuth)
    return () => window.removeEventListener(LOGIN_EVENT, loadAuth)
  }, [loadAuth])

  // sem motor: o editor no proprio aparelho funciona sozinho (sem login, que vive no motor)
  if (unreachable && deviceOnly) return <Shell auth={{ enabled: false, providers: {}, user: null }} onLogout={() => setDeviceOnly(false)} />
  if (unreachable) return <EngineConnect onDevice={() => { location.hash = 'device'; setDeviceOnly(true) }} />
  if (!auth) return null
  if (auth.enabled && !auth.user) {
    return <LoginPage cfg={auth} onLogged={(user) => { setAuth({ ...auth, user }); setCloudUser(true, user) }} />
  }
  return <Shell auth={auth} onLogout={async () => { await api.logout().catch(() => {}); loadAuth() }} />
}

function Shell({ auth, onLogout }: { auth: AuthConfig; onLogout: () => void }) {
  const [page, setPage] = useState<Page>(() => {
    const h = location.hash.slice(1) as Page
    return NAV.some((n) => n.id === h) ? h : 'youtube'
  })
  const area = NAV.find((n) => n.id === page)?.area ?? 'youtube'
  const isAdmin = auth.user?.role === 'admin'
  const nav = NAV.filter((n) => n.area === area && (n.id !== 'admin' || isAdmin))
  const { platforms, load: reloadAccounts } = usePlatforms()
  const [presets, setPresets] = useState<Presets | null>(null)
  const [offline, setOffline] = useState(false)

  const [busy, setBusy] = useState<{ n: number; pct: number }>({ n: 0, pct: 0 })
  // tutorial: abre sozinho na 1a entrada (depois do login) e fica no botao Tutorial do menu
  const [tutorial, setTutorial] = useState<'primeira' | 'ajuda' | null>(() => (tutorialVisto(auth.user?.id) ? null : 'primeira'))

  useEffect(() => { location.hash = page }, [page])
  // permissao de notificacao no primeiro clique (o navegador exige um gesto do usuario)
  useEffect(() => {
    const once = () => askNotify()
    document.addEventListener('click', once, { once: true })
    return () => document.removeEventListener('click', once)
  }, [])
  // contador de jobs ativos no menu e progresso no titulo da aba
  useEffect(() => {
    if (!presets) return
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
    if (presets) return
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
            <p className="text-[10px] uppercase tracking-[.18em] text-slate-500">pós-produção local</p>
          </div>
        </div>
        <div className="mb-3 grid gap-1 rounded-xl bg-slate-950/50 p-1">
          {AREAS.map((a) => (
            <button key={a.id} onClick={() => setPage(FIRST[a.id])} title={a.label}
              className={`flex items-center justify-center gap-2 rounded-lg px-2 py-2 text-xs font-semibold uppercase tracking-wider transition lg:justify-start
                ${area === a.id ? 'bg-white/10 text-white' : 'text-slate-500 hover:text-slate-300'}`}>
              <a.icon className={`h-4 w-4 shrink-0 ${area === a.id ? a.color : ''}`} /><span className="hidden lg:inline">{a.label}</span>
            </button>
          ))}
        </div>
        {nav.map((n) => (
          <button key={n.id} onClick={() => setPage(n.id)} title={n.label}
            className={`flex items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium transition
              ${page === n.id ? 'bg-gradient-to-r from-cyan-400/20 to-fuchsia-500/10 text-cyan-100 shadow-[inset_2px_0_0_#22d3ee]' : 'text-slate-400 hover:bg-white/5 hover:text-slate-200'}`}>
            <span className="relative">
              <n.icon className="h-5 w-5 shrink-0" />
              {n.id === 'queue' && busy.n > 0 && <span className="absolute -right-2 -top-2 grid h-4 min-w-4 place-items-center rounded-full bg-fuchsia-500 px-1 text-[10px] font-bold text-white">{busy.n}</span>}
            </span>
            <span className="hidden lg:inline">{n.label}</span>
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
          <div className="hidden px-2 text-[10px] uppercase tracking-widest text-slate-600 lg:block">v0.6 · motor local</div>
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
        {offline && page !== 'cloud' && page !== 'device' && <EngineOffline go={() => setPage('device')} />}
        <OAuthNotice />
        {page === 'youtube' && <YouTubeStudioPage platforms={platforms} />}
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
        {page === 'device' && <Suspense fallback={<p className="text-sm text-slate-400">Carregando o editor...</p>}><DevicePage /></Suspense>}
        {page === 'clips' && <ClipsPage presets={presets} />}
        {page === 'captions' && <CaptionsPage presets={presets} />}
        {page === 'autoedit' && <AutoEditPage presets={presets} />}
        {page === 'brands' && <BrandsPage />}
        {page === 'queue' && <QueuePage go={setPage} />}
        {page === 'admin' && isAdmin && <AdminPage />}
        {page === 'cloud' && <CloudPage enabled={auth.enabled} user={auth.user} />}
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
            <n.icon className="h-5 w-5" />{n.label}
            {n.id === 'queue' && busy.n > 0 && <span className="absolute right-2 top-0 h-2 w-2 rounded-full bg-fuchsia-500" />}
          </button>
        ))}
      </nav>
    </div>
  )
}

/** Site da Vercel antes de achar o motor do PC: nada funciona sem ele, entao nao mostra o app. */
function EngineConnect({ onDevice }: { onDevice: () => void }) {
  const [url, setUrl] = useState(engineBase())
  return (
    <div className="relative z-10 grid min-h-full place-items-center p-4">
      <div className="glass glass-hud w-full max-w-lg p-7 text-sm text-slate-300">
        <div className="mb-5 flex items-center gap-3">
          <img src="/logo.svg" className="h-12 w-12" />
          <div>
            <p className="font-hud text-3xl leading-none tracking-widest neon-text">CLIPFORGE</p>
            <p className="text-xs text-slate-400">Procurando o motor no seu PC...</p>
          </div>
        </div>
        <p>Este site é só a interface. Login, vídeos e processamento ficam no motor do seu PC.</p>
        <ol className="mt-3 list-decimal space-y-1.5 pl-5 text-slate-300">
          <li>No PC, abra <code className="font-mono">scripts\iniciar.bat</code> e espere a janela preta mostrar o endereço.</li>
          <li>Se o Chrome perguntar sobre acessar dispositivos da rede local, clique em <b>Permitir</b>.</li>
          <li>Esta página conecta sozinha e pede o login.</li>
        </ol>
        <p className="mt-3 text-xs text-slate-400">
          Firefox, Safari, Brave e janela anônima bloqueiam essa conexão: neles, use{' '}
          <a className="underline" href={engineBase() + '/'}>{engineBase()}</a> direto. No celular, use o QR code do Painel.
        </p>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <span className="label">Endereço do motor</span>
          <input className="field !w-56 !py-1" value={url} onChange={(e) => setUrl(e.target.value)} />
          <button className="btn btn-ghost !py-1" onClick={() => { setEngineBase(url); location.reload() }}>Salvar</button>
        </div>
        <div className="mt-4 border-t border-white/10 pt-4">
          <p className="text-xs text-slate-400">Sem o PC por perto? Vídeos curtos podem ser editados aqui mesmo, no aparelho.</p>
          <button className="btn btn-primary mt-2 !py-1" onClick={onDevice}>Editar neste aparelho</button>
        </div>
      </div>
    </div>
  )
}

function EngineOffline({ go }: { go: () => void }) {
  const [url, setUrl] = useState(engineBase() || 'http://127.0.0.1:8000')
  return (
    <div className="mb-5 rounded-xl border border-amber-400/30 bg-amber-950/30 px-4 py-3 text-sm text-amber-100">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-semibold">O motor do ClipForge no PC não está respondendo.</p>
        <button className="btn btn-primary !py-1" onClick={go}>Editar neste aparelho</button>
      </div>
      <p className="mt-1 text-amber-200/80">
        O processamento (FFmpeg e Whisper) roda no seu PC. Abra <code className="font-mono">scripts\iniciar.bat</code> e
        aguarde; esta página conecta sozinha. No Chrome, se aparecer um pedido para acessar dispositivos da rede local, clique em Permitir.
      </p>
      {matchMedia('(pointer: coarse)').matches && (
        <p className="mt-2 text-amber-200/80">
          No celular: no PC, abra <code className="font-mono">scripts\iniciar-celular.bat</code> e leia o QR code que aparece no Painel.
          O celular precisa estar no mesmo Wi-Fi.
        </p>
      )}
      {location.protocol === 'https:' && <div className="mt-3 flex flex-wrap items-center gap-2">
        <span className="label">Endereço do motor</span>
        <input className="field !w-64 !py-1" value={url} onChange={(e) => setUrl(e.target.value)} />
        <button className="btn btn-ghost !py-1" onClick={() => { setEngineBase(url); location.reload() }}>Salvar</button>
      </div>}
    </div>
  )
}
