import { useEffect, useState } from 'react'
import { Crown, ShieldOff, Users } from 'lucide-react'
import { api } from '../lib/api'
import { Card, ErrorNote } from '../components/ui'

const KIND: Record<string, string> = { transcribe: 'Transcrição', clips: 'Cortes', clip_render: 'Re-render', autoedit: 'Auto-Editor',
  captions_render: 'Legenda', youtube_edit: 'YouTube', social_pack: 'Redes', thumbnail: 'Thumbnails', publish: 'Publicações', narration: 'Voz IA', voice_tts: 'Texto em voz', voice_preview: 'Prévia de voz', voice_clone_install: 'Motor de clonagem' }

export function AdminPage() {
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState<string | null>(null)
  const load = () => api.adminOverview().then(setData).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])
  if (error) return <ErrorNote error={error} />
  if (!data) return null
  return (
    <div className="grid gap-5">
      <Card title="Usuários neste PC" icon={<Users className="h-5 w-5" />}>
        <div className="grid gap-2">
          {data.users.map((u: any) => (
            <div key={u.id} className="flex flex-wrap items-center gap-3 rounded-xl bg-slate-900/40 px-4 py-3 text-sm">
              {u.role === 'admin' ? <Crown className="h-4 w-4 text-amber-300" /> : <span className="h-4 w-4" />}
              <span className="min-w-0 flex-1 truncate">{u.name} <span className="text-slate-500">{u.email || u.phone}</span></span>
              <span className="rounded-lg bg-slate-800 px-2 py-0.5 text-xs">{u.provider ?? '—'}</span>
              <span className={`rounded-lg px-2 py-0.5 text-xs ${u.role === 'admin' ? 'bg-amber-400/15 text-amber-200' : 'bg-cyan-400/10 text-cyan-200'}`}>{u.role === 'admin' ? 'Admin' : 'Usuário'}</span>
              <span className="text-xs text-slate-400">{u.accounts.length} rede(s)</span>
              <span className="text-xs text-slate-500">{new Date(u.last_login * 1000).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })}</span>
              {u.role !== 'admin' && u.active_sessions > 0 && (
                <button className="btn btn-ghost !px-2.5 !py-1 text-xs hover:!text-rose-300"
                  onClick={() => window.confirm(`Desconectar ${u.name} deste PC?`) && api.adminRevoke(u.id).then(load)}>
                  <ShieldOff className="h-3.5 w-3.5" />Desconectar
                </button>
              )}
            </div>
          ))}
          {!data.users.length && <p className="text-sm text-slate-400">Ninguém entrou ainda.</p>}
        </div>
      </Card>
      <Card title="Uso" icon={<Crown className="h-5 w-5" />}>
        <div className="flex flex-wrap gap-2 text-sm">
          {Object.entries(data.jobs_by_kind).map(([k, n]) => <span key={k} className="rounded-lg bg-slate-800/70 px-3 py-1.5">{KIND[k] ?? k}: <b>{String(n)}</b></span>)}
        </div>
        <p className="mt-3 text-xs text-slate-500">Usuário comum: até {data.roles.user.max_clips} cortes por vez, publicação {data.roles.user.publish ? 'liberada' : 'bloqueada'}. Ajuste em ROLE_FEATURES (backend/app/auth.py).</p>
      </Card>
    </div>
  )
}
