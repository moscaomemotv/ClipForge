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

// No site publicado (https), o app roda no navegador por padrao, em qualquer maquina.
// O motor do PC so e procurado se a pessoa pediu ("Conectar ao PC"), para nao disparar
// o aviso de rede local do navegador em quem nunca instalou nada.
const USE_PC = 'clipforge.usePc'
const wantsPc = () => engineBase() === '' || localStorage.getItem(USE_PC) === '1'
export function connectPc(on: boolean) {
  if (on) localStorage.setItem(USE_PC, '1'); else localStorage.removeItem(USE_PC)
  location.hash = on ? 'home' : 'device'
  location.reload()
}
// o app instalado no PC abre este site com ?pc=1&engine=http://127.0.0.1:PORTA
;(() => {
  const q = new URLSearchParams(location.search)
  if (!q.has('pc')) return
  if (q.get('engine')) setEngineBase(q.get('engine')!)
  if (q.get('pc') === '0') localStorage.removeItem(USE_PC); else localStorage.setItem(USE_PC, '1')
  history.replaceState(null, '', location.pathname + location.hash)
})()
const LOCAL_AUTH: AuthConfig = { enabled: false, providers: {}, user: null }

export default function App() {
  const [auth, setAuth] = useState<AuthConfig | null>(null)
  // local = sem motor: o editor do navegador funciona sozinho (o login vive no motor do PC)
  const [local, setLocal] = useState<null | 'browser' | 'pc-offline'>(wantsPc() ? null : 'browser')
  const loadAuth = useCallback(() => {
    if (!wantsPc()) return
    api.authConfig().then((c) => { setLocal(null); setAuth(c); setCloudUser(c.enabled, c.user) })
      .catch(() => {
        if (engineBase() !== '') setLocal('pc-offline')
        else setAuth(LOCAL_AUTH)
      })
  }, [])
  useEffect(() => { loadAuth() }, [loadAuth])
  useEffect(() => {
    window.addEventListener(LOGIN_EVENT, loadAuth)
    return () => window.removeEventListener(LOGIN_EVENT, loadAuth)
  }, [loadAuth])

  if (local) return <Shell auth={LOCAL_AUTH} local={local} onLogout={() => {}} />
  if (!auth) return null
  if (auth.enabled && !auth.user) {
    return <LoginPage cfg={auth} onLogged={(user) => { setAuth({ ...auth, user }); setCloudUser(true, user) }} />
  }
  return <Shell auth={auth} onLogout={async () => { await api.logout().catch(() => {}); loadAuth() }} />
}

function Shell({ auth, onLogout, local = null }: { auth: AuthConfig; onLogout: () => void; local?: null | 'browser' | 'pc-offline' }) {
  const [page, setPage] = useState<Page>(() => {
    if (local) return 'device'
    const h = location.hash.slice(1) as Page
    return NAV.some((n) => n.id === h) ? h : 'youtube'
  })
  const area = NAV.find((n) => n.id === page)?.area ?? 'youtube'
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
            <p className="text-[10px] uppercase tracking-[.18em] text-slate-500">pós-produção local</p>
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
          <div className="hidden px-2 text-[10px] uppercase tracking-widest text-slate-600 lg:block">{local ? 'v0.7 · no navegador' : 'v0.7 · motor do PC'}</div>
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
        {local && <BrowserMode offline={local === 'pc-offline'} />}
        {!local && offline && page !== 'cloud' && page !== 'device' && <EngineOffline go={() => setPage('device')} />}
        <OAuthNotice />
        {local && page !== 'device' ? <NeedsPc page={page} open={(m) => { setDeviceMode(m); setPage('device') }} /> : <>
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
            <n.icon className="h-5 w-5" />{n.label}
            {n.id === 'queue' && busy.n > 0 && <span className="absolute right-2 top-0 h-2 w-2 rounded-full bg-fuchsia-500" />}
          </button>
        ))}
      </nav>
    </div>
  )
}

// o que cada modulo do PC tem de parecido no navegador
const IN_BROWSER: Partial<Record<Page, { mode: 'clips' | 'captions' | 'silence'; label: string }>> = {
  clips: { mode: 'clips', label: 'Cortes virais no navegador' },
  shorts: { mode: 'clips', label: 'Cortes virais no navegador' },
  social: { mode: 'clips', label: 'Cortes virais no navegador' },
  captions: { mode: 'captions', label: 'Legendar no navegador' },
  autoedit: { mode: 'silence', label: 'Tirar silêncios no navegador' },
}
const NEEDS: Partial<Record<Page, string>> = {
  youtube: 'baixar vídeos do YouTube e montar vídeos longos',
  text2video: 'buscar imagens, gerar a narração e montar o vídeo do roteiro',
  shorts: 'publicar Shorts direto no seu canal',
  thumbs: 'gerar thumbnails com as fontes e efeitos do PC',
  channel: 'guardar o acesso ao seu canal com segurança',
  social: 'publicar nas redes pelas suas contas',
  voice: 'gerar vozes com os modelos instalados no PC',
  clone: 'clonar voz, que precisa da força do PC',
  tts: 'gerar narração com as vozes do PC',
  home: 'acompanhar o motor e o modo celular',
  clips: 'cortar vídeos longos ou links do YouTube com reenquadramento no rosto',
  captions: 'legendar vídeos longos e editar a legenda palavra por palavra',
  autoedit: 'o Auto-Editor completo (cor, zooms, mixagem e masterização de áudio)',
  brands: 'aplicar marcas e kits visuais nos renders',
  cloud: 'sincronizar renders com a nuvem',
  admin: 'administrar usuários',
}

function NeedsPc({ page, open }: { page: Page; open: (m: 'clips' | 'captions' | 'silence') => void }) {
  const alt = IN_BROWSER[page]
  return (
    <div className="glass glass-hud max-w-2xl p-6 text-sm text-slate-300">
      <p className="text-base font-semibold text-slate-100">Este módulo usa o ClipForge do PC.</p>
      <p className="mt-2">Aqui ele serve para {NEEDS[page] ?? 'processar vídeos com a força do PC'}. Isso roda no app instalado no seu computador, que precisa estar ligado.</p>
      <div className="mt-4 grid gap-2 rounded-xl bg-slate-950/40 p-4">
        <p className="label">Funciona sem o PC, em qualquer aparelho</p>
        <p>Cortes virais com legenda, tirar silêncios, legendar e baixar a legenda em .srt. Tudo no navegador, e os vídeos ficam salvos no aparelho.</p>
        <p className="label mt-2">Precisa do PC ligado</p>
        <p>Link do YouTube, vídeos longos, Texto para Vídeo, vozes e clonagem, marcas, thumbnails e publicação nas redes.</p>
      </div>
      <div className="mt-5 flex flex-wrap gap-2">
        {alt && <button className="btn btn-primary" onClick={() => open(alt.mode)}>{alt.label}</button>}
        {!alt && <button className="btn btn-primary" onClick={() => open('clips')}>Abrir o editor do navegador</button>}
        <button className="btn btn-ghost" onClick={() => connectPc(true)}>Conectar ao PC</button>
      </div>
    </div>
  )
}

/** Aviso do modo navegador: tudo roda aqui; o PC e um turbo opcional. */
function BrowserMode({ offline }: { offline: boolean }) {
  const [open, setOpen] = useState(offline)
  const [url, setUrl] = useState(engineBase())
  return (
    <div className="mb-5 rounded-xl border border-cyan-400/25 bg-cyan-950/20 px-4 py-3 text-sm text-slate-300">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p>{offline
          ? <><b className="text-amber-200">O ClipForge do PC não respondeu.</b> Continue editando aqui no navegador, ou abra o app no PC e tente de novo.</>
          : <><b className="text-cyan-100">Funciona em qualquer aparelho.</b> Os vídeos são editados e salvos aqui mesmo, nada é enviado.</>}</p>
        <div className="flex gap-2">
          {offline && <button className="btn btn-ghost !py-1" onClick={() => location.reload()}>Tentar de novo</button>}
          {offline
            ? <button className="btn btn-ghost !py-1" onClick={() => connectPc(false)}>Usar só o navegador</button>
            : <button className="btn btn-ghost !py-1" onClick={() => setOpen((o) => !o)}>Tem o ClipForge no PC?</button>}
        </div>
      </div>
      {open && !offline && (
        <div className="mt-3 border-t border-white/10 pt-3 text-xs text-slate-400">
          <p>Com o ClipForge aberto no seu PC, este site usa a força dele para vídeos longos, link do YouTube, Auto-Editor completo, voz e publicação.
            No Chrome, se aparecer um pedido para acessar dispositivos da rede local, clique em Permitir.</p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <input className="field !w-56 !py-1" value={url} onChange={(e) => setUrl(e.target.value)} />
            <button className="btn btn-primary !py-1" onClick={() => { setEngineBase(url); connectPc(true) }}>Conectar ao PC</button>
          </div>
        </div>
      )}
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
