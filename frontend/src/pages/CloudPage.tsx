import { useEffect, useState } from 'react'
import { Cloud, CloudUpload, ExternalLink, LogOut, Mail, Trash2 } from 'lucide-react'
import { cloudEnabled, deleteRender, listRenders, signIn, signOut, signedUrl, uploadRender, useSession, type Render } from '../lib/cloud'
import { fmtTime } from '../lib/api'
import { Card, ErrorNote, Field } from '../components/ui'

const MOD: Record<string, string> = { clips: 'Corte', captions: 'Legenda', autoedit: 'Auto-Editor' }

export function CloudPage() {
  const session = useSession()
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState(false)
  const [items, setItems] = useState<Render[]>([])
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = () => listRenders().then(setItems).catch((e) => setError(e.message))
  useEffect(() => { if (session) load() }, [session])

  if (!cloudEnabled) {
    return (
      <Card title="Nuvem desativada" icon={<Cloud className="h-5 w-5" />}>
        <p className="text-sm text-slate-300">Configure <code>VITE_SUPABASE_URL</code> e <code>VITE_SUPABASE_ANON_KEY</code> no arquivo <code>frontend/.env</code> (ou nas variáveis da Vercel) para ativar login e histórico na nuvem.</p>
      </Card>
    )
  }

  if (!session) {
    return (
      <Card title="Entrar" icon={<Mail className="h-5 w-5" />} className="max-w-lg">
        {sent ? <p className="text-sm text-emerald-300">Enviei um link de acesso para {email}. Abra o e-mail neste navegador.</p> : (
          <form className="grid gap-3" onSubmit={async (e) => {
            e.preventDefault(); setError(null)
            try { await signIn(email); setSent(true) } catch (err: any) { setError(err.message) }
          }}>
            <Field label="E-mail"><input className="field" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
            <button className="btn btn-primary">Receber link de acesso</button>
          </form>
        )}
        <ErrorNote error={error} />
      </Card>
    )
  }

  async function act(id: string, fn: () => Promise<any>) {
    setBusy(id); setError(null)
    try { await fn(); await load() } catch (e: any) { setError(e.message) } finally { setBusy(null) }
  }

  return (
    <Card title="Histórico na nuvem" icon={<Cloud className="h-5 w-5" />}
      right={<button className="btn btn-ghost !px-3 !py-1.5 text-xs" onClick={signOut}><LogOut className="h-3.5 w-3.5" />{session.user.email}</button>}>
      <ErrorNote error={error} />
      {items.length === 0 ? <p className="text-sm text-slate-400">Nada por aqui ainda. Tudo que você renderizar logado aparece nesta lista.</p> : (
        <div className="grid gap-2">
          {items.map((r) => (
            <div key={r.id} className="flex flex-wrap items-center gap-3 rounded-xl bg-slate-900/40 px-4 py-3 text-sm">
              <span className="w-24 shrink-0 rounded-lg bg-cyan-400/10 px-2 py-0.5 text-center text-xs text-cyan-200">{MOD[r.module]}</span>
              <span className="min-w-0 flex-1 truncate" title={r.title}>{r.title}</span>
              {r.score != null && <span className="font-hud text-lg text-emerald-300">{Math.round(r.score)}</span>}
              <span className="text-xs text-slate-400">{r.duration ? fmtTime(r.duration) : ''}</span>
              <span className="w-28 text-right text-xs text-slate-500">{new Date(r.created_at).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })}</span>
              {r.storage_path ? (
                <button className="btn btn-ghost !px-3 !py-1.5 text-xs" disabled={busy === r.id}
                  onClick={() => act(r.id, async () => window.open(await signedUrl(r.storage_path!), '_blank'))}>
                  <ExternalLink className="h-3.5 w-3.5" />Abrir (link 7 dias)
                </button>
              ) : (
                <button className="btn btn-ghost !px-3 !py-1.5 text-xs" disabled={busy === r.id || !r.local_url}
                  onClick={() => act(r.id, () => uploadRender(r))}>
                  <CloudUpload className="h-3.5 w-3.5" />{busy === r.id ? 'Enviando...' : 'Enviar para a nuvem'}
                </button>
              )}
              <button className="btn btn-ghost !p-2 hover:!text-rose-300" title="Apagar do histórico" disabled={busy === r.id}
                onClick={() => window.confirm('Apagar este item do histórico?') && act(r.id, () => deleteRender(r))}>
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          ))}
        </div>
      )}
    </Card>
  )
}
