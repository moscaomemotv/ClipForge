import { useEffect, useState } from 'react'
import { Captions, Cloud, LayoutDashboard, Scissors, Wand } from 'lucide-react'
import { api, engineBase, setEngineBase, type Presets } from './lib/api'
import { CloudPage } from './pages/CloudPage'
import { Dashboard } from './pages/Dashboard'
import { CaptionsPage } from './pages/CaptionsPage'
import { ClipsPage } from './pages/ClipsPage'
import { AutoEditPage } from './pages/AutoEditPage'

export type Page = 'home' | 'clips' | 'captions' | 'autoedit' | 'cloud'

const NAV: { id: Page; label: string; icon: any }[] = [
  { id: 'home', label: 'Painel', icon: LayoutDashboard },
  { id: 'clips', label: 'Cortes', icon: Scissors },
  { id: 'captions', label: 'Legendas', icon: Captions },
  { id: 'autoedit', label: 'Auto-Editor', icon: Wand },
  { id: 'cloud', label: 'Nuvem', icon: Cloud },
]

export default function App() {
  const [page, setPage] = useState<Page>(() => (location.hash.slice(1) as Page) || 'home')
  const [presets, setPresets] = useState<Presets | null>(null)
  const [offline, setOffline] = useState(false)

  useEffect(() => { location.hash = page }, [page])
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
      <aside className="glass sticky top-4 m-4 flex h-[calc(100vh-2rem)] w-20 shrink-0 flex-col items-center gap-2 py-5 lg:w-56 lg:items-stretch lg:px-3">
        <div className="mb-6 flex items-center gap-3 px-2">
          <img src="/logo.svg" className="h-10 w-10" />
          <div className="hidden lg:block">
            <p className="font-hud text-2xl leading-none tracking-widest neon-text">CLIPFORGE</p>
            <p className="text-[10px] uppercase tracking-[.18em] text-slate-500">pós-produção local</p>
          </div>
        </div>
        {NAV.map((n) => (
          <button key={n.id} onClick={() => setPage(n.id)} title={n.label}
            className={`flex items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium transition
              ${page === n.id ? 'bg-gradient-to-r from-cyan-400/20 to-fuchsia-500/10 text-cyan-100 shadow-[inset_2px_0_0_#22d3ee]' : 'text-slate-400 hover:bg-white/5 hover:text-slate-200'}`}>
            <n.icon className="h-5 w-5 shrink-0" /><span className="hidden lg:inline">{n.label}</span>
          </button>
        ))}
        <div className="mt-auto hidden px-2 text-[10px] uppercase tracking-widest text-slate-600 lg:block">v0.2 · motor local</div>
      </aside>
      <main className="min-w-0 flex-1 p-4 pl-0">
        <header className="mb-5 flex items-end justify-between">
          <div>
            <p className="label">Módulo</p>
            <h1 className="font-hud text-4xl tracking-wider">{NAV.find((n) => n.id === page)?.label}</h1>
          </div>
          <div className="scan hidden h-px w-1/3 md:block" />
        </header>
        {offline && page !== 'cloud' && <EngineOffline />}
        {page === 'home' && <Dashboard go={setPage} />}
        {page === 'clips' && <ClipsPage presets={presets} />}
        {page === 'captions' && <CaptionsPage presets={presets} />}
        {page === 'autoedit' && <AutoEditPage presets={presets} />}
        {page === 'cloud' && <CloudPage />}
      </main>
    </div>
  )
}

function EngineOffline() {
  const [url, setUrl] = useState(engineBase() || 'http://127.0.0.1:8000')
  return (
    <div className="mb-5 rounded-xl border border-amber-400/30 bg-amber-950/30 px-4 py-3 text-sm text-amber-100">
      <p className="font-semibold">O motor do ClipForge não está respondendo.</p>
      <p className="mt-1 text-amber-200/80">
        O processamento (FFmpeg e Whisper) roda no seu PC. Abra <code className="font-mono">scripts\iniciar.bat</code> e
        aguarde; esta página conecta sozinha. No Chrome, se aparecer um pedido para acessar dispositivos da rede local, clique em Permitir.
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <span className="label">Endereço do motor</span>
        <input className="field !w-64 !py-1" value={url} onChange={(e) => setUrl(e.target.value)} />
        <button className="btn btn-ghost !py-1" onClick={() => { setEngineBase(url); location.reload() }}>Salvar</button>
      </div>
    </div>
  )
}
