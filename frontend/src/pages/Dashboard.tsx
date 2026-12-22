import { useEffect, useState } from 'react'
import { Activity, Captions, Cpu, FileVideo, Scissors, Smartphone, Wand } from 'lucide-react'
import { api, type Job } from '../lib/api'
import { Card } from '../components/ui'
import { InstallApp } from '../components/InstallApp'
import type { Page } from '../App'

const KIND: Record<string, string> = { transcribe: 'Transcrição', captions_render: 'Legenda queimada', clips: 'Cortes',
  clip_render: 'Re-render de corte', autoedit: 'Edição automática', t2v_auto: 'Texto para vídeo', t2v_plan: 'Cenas do vídeo',
  t2v_render: 'Texto para vídeo', t2v_script: 'Roteiro por IA', t2v_draw: 'Figura por IA', t2v_narrate: 'Narração' }
const STATUS: Record<string, string> = { queued: 'na fila', running: 'rodando', done: 'concluído', error: 'erro', canceled: 'cancelado' }

export function Dashboard({ go }: { go: (p: Page) => void }) {
  const [health, setHealth] = useState<any>(null)
  const [jobs, setJobs] = useState<Job[]>([])
  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth({ ok: false }))
    const load = () => api.jobs().then(setJobs).catch(() => {})
    load()
    const t = setInterval(load, 3000)
    return () => clearInterval(t)
  }, [])

  const modules: { id: Page; title: string; desc: string; icon: any }[] = [
    { id: 'autoedit', title: 'Editar meu vídeo', desc: 'Envie o que você gravou. Sai sem silêncios, legendado e com som limpo. Efeitos e figuras são opcionais.', icon: Wand },
    { id: 'captions', title: 'Legendar vídeo', desc: 'Envie um vídeo e baixe com a legenda pronta. Dá para corrigir qualquer palavra.', icon: Captions },
    { id: 'text2video', title: 'Texto para vídeo', desc: 'Escreva uma ideia ou cole o texto da IA. O app narra, desenha as figuras e monta. Bom para canal dark.', icon: FileVideo },
    { id: 'clips', title: 'Cortes de vídeo longo', desc: 'Link do YouTube ou vídeo longo. O app acha os melhores trechos e faz em 9:16.', icon: Scissors },
  ]

  return (
    <div className="grid grid-cols-1 gap-5">
      <InstallApp />
      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
        {modules.map((m) => (
          <button key={m.id} onClick={() => go(m.id)} className="glass glass-hud group p-6 text-left transition hover:-translate-y-1">
            <m.icon className="h-8 w-8 text-cyan-300 transition group-hover:drop-shadow-[0_0_12px_rgba(34,211,238,.9)]" />
            <h3 className="mt-4 font-hud text-3xl tracking-wide">{m.title}</h3>
            <p className="mt-2 text-sm text-slate-400">{m.desc}</p>
          </button>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[320px_1fr]">
        <Card title="Sistema" icon={<Cpu className="h-5 w-5" />}>
          {!health ? <p className="text-sm text-slate-400">Verificando...</p> : (
            <ul className="grid gap-2 text-sm">
              <Row k="FFmpeg" v={health.ffmpeg ? 'OK' : 'NÃO ENCONTRADO'} ok={health.ffmpeg} />
              <Row k="Encoder de vídeo" v={health.encoder ?? '-'} ok={!!health.encoder} />
              <Row k="Transcrição" v={`${health.whisper_model ?? '-'} · ${health.whisper_device ?? '-'}`} ok={!!health.whisper_model} />
              <li className="truncate text-xs text-slate-500" title={health.data_dir}>Dados: {health.data_dir}</li>
            </ul>
          )}
        </Card>
        <Card title="Atividade" icon={<Activity className="h-5 w-5" />}>
          {jobs.length === 0 ? <p className="text-sm text-slate-400">Nada feito ainda. Escolha acima o que você quer fazer.</p> : (
            <div className="grid max-h-80 gap-2 overflow-y-auto">
              {jobs.slice(0, 20).map((j) => (
                <div key={j.id} className="flex items-center gap-3 rounded-xl bg-slate-900/40 px-3 py-2 text-sm">
                  <span className="w-36 shrink-0">{KIND[j.kind] ?? j.kind}</span>
                  <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-800">
                    <div className="h-full bg-gradient-to-r from-cyan-400 to-fuchsia-500" style={{ width: `${j.progress * 100}%` }} />
                  </div>
                  <span className={`w-24 text-right text-xs ${j.status === 'error' ? 'text-rose-300' : j.status === 'done' ? 'text-emerald-300' : 'text-cyan-200'}`}>{STATUS[j.status]}</span>
                  <span className="w-14 text-right text-xs text-slate-500">{new Date(j.created_at * 1000).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}</span>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
      <PhoneCard />
    </div>
  )
}

/** Modo celular: QR code para abrir o ClipForge no celular pelo Wi-Fi de casa. */
function PhoneCard() {
  const [lan, setLan] = useState<Awaited<ReturnType<typeof api.lan>> | null>(null)
  useEffect(() => { api.lan().then(setLan).catch(() => {}) }, [])
  if (!lan) return null  // no celular essa rota e bloqueada: o cartao so aparece no PC
  return (
    <Card title="Usar no celular" icon={<Smartphone className="h-5 w-5" />}>
      {lan.enabled && lan.url ? (
        <div className="flex flex-wrap items-center gap-6">
          {lan.qr_svg && <img alt="QR code" className="h-44 w-44 rounded-xl bg-white p-2"
            src={'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(lan.qr_svg)} />}
          <div className="grid gap-2 text-sm">
            <p className="text-slate-300">Com o celular no <b>mesmo Wi-Fi</b> do PC, aponte a câmera para o QR code.</p>
            <p className="text-slate-400">Ou abra <code className="font-mono text-cyan-200">http://{lan.ip}:{lan.port}</code> e digite o código:</p>
            <p className="font-hud text-4xl tracking-[.3em] neon-text">{lan.key}</p>
            <p className="text-xs text-slate-500">O processamento continua no PC: deixe o ClipForge aberto aqui enquanto usa o celular.</p>
          </div>
        </div>
      ) : (
        <div className="grid gap-2 text-sm text-slate-300">
          <p>Quer gerar cortes pelo celular? Feche esta janela do motor e abra <code className="font-mono text-cyan-200">scripts\iniciar-celular.bat</code>.</p>
          <p className="text-slate-400">Na primeira vez o Windows pergunta se o Python pode usar a rede: marque <b>Redes privadas</b> e clique em Permitir. Depois o QR code aparece aqui.</p>
        </div>
      )}
    </Card>
  )
}

function Row({ k, v, ok }: { k: string; v: string; ok: boolean }) {
  return (
    <li className="flex items-center justify-between gap-2">
      <span className="text-slate-400">{k}</span>
      <span className={`flex items-center gap-2 font-mono text-xs ${ok ? 'text-emerald-300' : 'text-rose-300'}`}>
        <span className={`h-2 w-2 rounded-full ${ok ? 'bg-emerald-400 shadow-[0_0_8px_#34d399]' : 'bg-rose-400'}`} />{v}
      </span>
    </li>
  )
}
