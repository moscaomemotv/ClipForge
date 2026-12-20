import { useEffect, useState } from 'react'
import { Check, Copy, ExternalLink, Link2, Loader2, Send, Unlink } from 'lucide-react'
import { api, type Platform } from '../lib/api'
import { useJob } from '../lib/useJob'
import { Card, ErrorNote, Field, JobBar } from './ui'

export const BRAND: Record<string, { color: string; short: string }> = {
  youtube: { color: '#FF0033', short: 'YT' },
  instagram: { color: '#E1306C', short: 'IG' },
  tiktok: { color: '#25F4EE', short: 'TT' },
  facebook: { color: '#1877F2', short: 'FB' },
  kwai: { color: '#FF7A00', short: 'KW' },
}

export function NetBadge({ id, size = 28 }: { id: string; size?: number }) {
  const b = BRAND[id] ?? { color: '#64748b', short: id.slice(0, 2).toUpperCase() }
  return (
    <span className="grid shrink-0 place-items-center rounded-lg font-hud tracking-wider text-white"
      style={{ width: size, height: size, background: b.color, fontSize: size * 0.45, boxShadow: `0 0 14px -2px ${b.color}` }}>
      {b.short}
    </span>
  )
}

/** Hook com as contas vinculadas (atualiza quando voltar do OAuth). */
export function usePlatforms() {
  const [platforms, setPlatforms] = useState<Platform[]>([])
  const [error, setError] = useState<string | null>(null)
  const load = () => api.accounts().then((r) => setPlatforms(r.platforms)).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])
  return { platforms, load, error }
}

/** Aviso que volta do OAuth (?conta_ok= / ?conta_erro=). */
export function OAuthNotice() {
  const q = new URLSearchParams(location.search)
  const ok = q.get('conta_ok'), err = q.get('conta_erro')
  if (!ok && !err) return null
  const clear = () => history.replaceState(null, '', location.pathname + location.hash)
  return (
    <div className={`mb-4 flex items-center justify-between gap-3 rounded-xl border px-4 py-3 text-sm ${ok ? 'border-emerald-400/30 bg-emerald-950/40 text-emerald-100' : 'border-rose-400/30 bg-rose-950/40 text-rose-100'}`}>
      <span>{ok || err}</span><button className="text-xs opacity-70 hover:opacity-100" onClick={clear}>fechar</button>
    </div>
  )
}

export function AccountsPanel({ only, title = 'Contas vinculadas', platforms, reload }: {
  only: string[]; title?: string; platforms: Platform[]; reload: () => void
}) {
  const [open, setOpen] = useState<string | null>(null)
  const list = platforms.filter((p) => only.includes(p.id))
  return (
    <Card title={title} icon={<Link2 className="h-5 w-5" />}>
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {list.map((p) => (
          <div key={p.id} className="rounded-xl border border-slate-700/60 bg-slate-900/40 p-4">
            <div className="flex items-center gap-3">
              <NetBadge id={p.id} />
              <div className="min-w-0 flex-1">
                <p className="font-semibold">{p.label}</p>
                <p className="text-xs text-slate-400">{p.accounts.length ? `${p.accounts.length} conta(s) vinculada(s)` : p.publish ? 'Não vinculado' : 'Exportação manual'}</p>
              </div>
              {p.provider && (
                p.configured
                  ? <a className="btn btn-ghost !px-3 !py-1.5 text-xs" href={api.connectUrl(p.id)}><Link2 className="h-3.5 w-3.5" />{p.accounts.length ? 'Adicionar' : 'Vincular'}</a>
                  : <button className="btn btn-ghost !px-3 !py-1.5 text-xs" onClick={() => setOpen(open === p.id ? null : p.id)}>Configurar</button>
              )}
            </div>
            {p.accounts.map((a) => (
              <div key={a.id} className="mt-3 flex items-center gap-2 rounded-lg bg-slate-950/50 px-2 py-1.5 text-sm">
                {a.avatar ? <img src={a.avatar} className="h-6 w-6 rounded-full" referrerPolicy="no-referrer" /> : <Check className="h-4 w-4 text-emerald-400" />}
                <span className="min-w-0 flex-1 truncate">{a.name}</span>
                {a.extra?.subscribers && <span className="text-xs text-slate-400">{Number(a.extra.subscribers).toLocaleString('pt-BR')} inscritos</span>}
                <button title="Desvincular" className="text-slate-500 hover:text-rose-300"
                  onClick={() => window.confirm(`Desvincular ${a.name}?`) && api.disconnect(a.id).then(reload)}>
                  <Unlink className="h-4 w-4" />
                </button>
              </div>
            ))}
            {(open === p.id || (!p.provider)) && (
              <p className="mt-3 text-xs leading-relaxed text-slate-400">
                {p.help}
                {p.provider && !p.configured && <> Coloque as chaves no arquivo <code>.env</code> do ClipForge e cadastre este endereço de retorno no app: <code className="break-all text-cyan-200">{p.redirect_uri}</code></>}
              </p>
            )}
          </div>
        ))}
      </div>
    </Card>
  )
}

export function CopyBtn({ text }: { text: string }) {
  const [ok, setOk] = useState(false)
  return (
    <button className="btn btn-ghost !px-2.5 !py-1 text-xs" onClick={() => navigator.clipboard.writeText(text).then(() => { setOk(true); setTimeout(() => setOk(false), 1500) })}>
      {ok ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}{ok ? 'Copiado' : 'Copiar'}
    </button>
  )
}

/** Envia um video pronto para uma conta vinculada (YouTube, Instagram ou TikTok). */
export function PublishPanel({ video, platforms, allowed, defaults, kind = 'video', thumbnail }: {
  video: string; platforms: Platform[]; allowed: string[]
  defaults: { title: string; description: string; tags?: string[] }; kind?: 'video' | 'short'; thumbnail?: string | null
}) {
  const accs = platforms.filter((p) => allowed.includes(p.id) && p.publish).flatMap((p) => p.accounts)
  const [accSel, setAcc] = useState('')
  const [title, setTitle] = useState(defaults.title)
  const [desc, setDesc] = useState(defaults.description)
  const [privacy, setPrivacy] = useState('private')
  const [when, setWhen] = useState('')
  const [error, setError] = useState<string | null>(null)
  const job = useJob()
  useEffect(() => { setTitle(defaults.title); setDesc(defaults.description) }, [defaults.title, defaults.description])
  const acc = accs.some((a) => a.id === accSel) ? accSel : accs[0]?.id ?? ''
  const account = accs.find((a) => a.id === acc)
  const r = job.job?.status === 'done' ? job.job.result : null

  if (!accs.length) {
    return <p className="text-sm text-slate-400">Vincule uma conta ({allowed.join(', ')}) para publicar direto daqui. Sem conta, use o botão Baixar.</p>
  }
  async function go() {
    setError(null)
    try {
      job.setJob(await api.publish({ account_id: acc, video, meta: {
        title, description: desc, tags: defaults.tags ?? [], privacy, kind, thumbnail: kind === 'video' ? thumbnail : null,
        publish_at: account?.platform === 'youtube' && when ? new Date(when).toISOString() : null,
      } }))
    } catch (e: any) { setError(e.message) }
  }
  return (
    <div className="grid gap-3">
      <div className="grid gap-3 md:grid-cols-2">
        <Field label="Conta">
          <select className="field" value={acc} onChange={(e) => setAcc(e.target.value)}>
            {accs.map((a) => <option key={a.id} value={a.id}>{a.platform.toUpperCase()} · {a.name}</option>)}
          </select>
        </Field>
        <Field label="Visibilidade">
          <select className="field" value={privacy} onChange={(e) => setPrivacy(e.target.value)}>
            <option value="private">Privado</option>
            {account?.platform === 'youtube' && <option value="unlisted">Não listado</option>}
            <option value="public">Público</option>
          </select>
        </Field>
      </div>
      {account?.platform === 'youtube' && <Field label="Título (até 100)"><input className="field" maxLength={100} value={title} onChange={(e) => setTitle(e.target.value)} /></Field>}
      <Field label={account?.platform === 'youtube' ? 'Descrição' : 'Legenda do post'}>
        <textarea className="field min-h-28" value={desc} onChange={(e) => setDesc(e.target.value)} />
      </Field>
      {account?.platform === 'youtube' && (
        <Field label="Agendar (opcional)" hint="O YouTube publica sozinho na data; até lá o vídeo fica privado.">
          <input type="datetime-local" className="field" value={when} onChange={(e) => setWhen(e.target.value)} />
        </Field>
      )}
      <button className="btn btn-primary" disabled={job.running || !acc} onClick={go}>
        {job.running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}Publicar
      </button>
      <ErrorNote error={error} />
      <JobBar job={job.job} />
      {r && (
        <div className="rounded-xl border border-emerald-400/30 bg-emerald-950/30 p-3 text-sm text-emerald-100">
          Enviado para {r.account}. {r.url && <a className="inline-flex items-center gap-1 underline" href={r.url} target="_blank" rel="noreferrer">Abrir <ExternalLink className="h-3.5 w-3.5" /></a>}
          {r.privacy === 'private' && account?.platform === 'youtube' && <p className="mt-1 text-xs text-emerald-200/80">Apps do Google ainda não verificados deixam o vídeo privado até a verificação do app.</p>}
          {r.warning && <p className="mt-1 text-xs text-amber-200">{r.warning}</p>}
        </div>
      )}
    </div>
  )
}
