import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Check, Copy, ExternalLink, KeyRound, Link2, Loader2, Send, Unlink, X } from 'lucide-react'
import { api, type OAuthApp, type Platform } from '../lib/api'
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
export function usePlatforms(enabled = true) {
  const [platforms, setPlatforms] = useState<Platform[]>([])
  const [error, setError] = useState<string | null>(null)
  const load = () => { if (enabled) api.accounts().then((r) => setPlatforms(r.platforms)).catch((e) => setError(e.message)) }
  useEffect(() => {
    load()
    // a janelinha de autorizacao avisa por aqui quando termina
    let bc: BroadcastChannel | null = null
    try { bc = new BroadcastChannel('clipforge-contas'); bc.onmessage = () => load() } catch { /* navegador antigo */ }
    const onStorage = (e: StorageEvent) => { if (e.key === 'clipforge-conta') load() }
    window.addEventListener('storage', onStorage)
    return () => { bc?.close(); window.removeEventListener('storage', onStorage) }
  }, [])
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

/** Ultimo resultado vindo da janelinha de autorizacao. */
function usePopupResult(onDone: (d: { ok: boolean; msg: string }) => void) {
  const cb = useRef(onDone); cb.current = onDone
  useEffect(() => {
    let bc: BroadcastChannel | null = null
    try { bc = new BroadcastChannel('clipforge-contas'); bc.onmessage = (e) => cb.current(e.data) } catch { /* sem suporte */ }
    const onStorage = (e: StorageEvent) => {
      if (e.key === 'clipforge-conta' && e.newValue) try { cb.current(JSON.parse(e.newValue)) } catch { /* ignora */ }
    }
    window.addEventListener('storage', onStorage)
    return () => { bc?.close(); window.removeEventListener('storage', onStorage) }
  }, [])
}

/** Abre a autorizacao da rede numa janelinha; o vinculo termina sozinho quando ela volta. */
function openAuthWindow(platform: string) {
  const w = 520, h = 720
  const left = window.screenX + Math.max(0, (window.outerWidth - w) / 2)
  const top = window.screenY + Math.max(0, (window.outerHeight - h) / 2)
  const win = window.open(api.connectUrl(platform, true), 'clipforge-conectar', `popup=yes,width=${w},height=${h},left=${left},top=${top}`)
  if (!win) location.href = api.connectUrl(platform) // bloqueador de pop-up: vai na mesma aba
  return win
}

export function ConnectButton({ p, onChange, compact }: { p: Platform; onChange: () => void; compact?: boolean }) {
  const [wizard, setWizard] = useState(false)
  const [waiting, setWaiting] = useState(false)
  const [note, setNote] = useState<{ ok: boolean; msg: string } | null>(null)
  usePopupResult((d) => { setWaiting(false); setNote(d); onChange() })
  useEffect(() => {
    if (!waiting) return
    const t = setTimeout(() => setWaiting(false), 5 * 60_000)
    return () => clearTimeout(t)
  }, [waiting])
  if (!p.provider) return null
  function go() {
    setNote(null)
    if (!p.configured) { setWizard(true); return }
    if (openAuthWindow(p.id)) setWaiting(true)
  }
  return (
    <>
      <button className={`btn ${p.accounts.length ? 'btn-ghost' : 'btn-primary'} ${compact ? '!px-3 !py-1.5 text-xs' : ''}`} onClick={go} disabled={waiting}>
        {waiting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Link2 className="h-4 w-4" />}
        {waiting ? 'Aguardando…' : p.accounts.length ? 'Conectar outra' : 'Conectar conta'}
      </button>
      {note && (
        <p className={`basis-full text-xs ${note.ok ? 'text-emerald-300' : 'text-rose-300'}`}>{note.msg}</p>
      )}
      {wizard && (
        <AppWizard provider={p.provider} onClose={() => setWizard(false)}
          onSaved={() => { setWizard(false); onChange(); if (openAuthWindow(p.id)) setWaiting(true) }} />
      )}
    </>
  )
}

/** Assistente: cria o app OAuth na plataforma (1 vez por PC) e cola as chaves aqui. */
export function AppWizard({ provider, onClose, onSaved }: { provider: string; onClose: () => void; onSaved: () => void }) {
  const [app, setApp] = useState<OAuthApp | null>(null)
  const [canEdit, setCanEdit] = useState(true)
  const [cid, setCid] = useState('')
  const [sec, setSec] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    api.oauthApps().then((r) => { setApp(r.apps.find((a) => a.id === provider) ?? null); setCanEdit(r.can_edit) })
      .catch((e) => setError(e.message))
  }, [provider])
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k)
  }, [onClose])
  async function save() {
    setBusy(true); setError(null)
    try { await api.saveOAuthApp(provider, cid, sec); setSec(''); onSaved() } catch (e: any) { setError(e.message) } finally { setBusy(false) }
  }
  return createPortal(
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/70 p-4 backdrop-blur-sm" onClick={onClose}>
      <div className="glass max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-2xl border border-cyan-400/20 bg-slate-950/95 p-6" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center gap-3">
          <KeyRound className="h-5 w-5 text-cyan-300" />
          <h3 className="flex-1 font-hud text-lg tracking-wider">Conectar {app?.label ?? ''}</h3>
          <button className="text-slate-400 hover:text-white" onClick={onClose} aria-label="Fechar"><X className="h-5 w-5" /></button>
        </div>
        {!app ? <div className="py-8 text-center"><Loader2 className="mx-auto h-6 w-6 animate-spin text-cyan-300" /><ErrorNote error={error} /></div> : (
          <div className="grid gap-4 text-sm">
            <p className="text-slate-300">
              Só falta isto na primeira vez: a {app.label.split(' ')[0]} exige que cada programa tenha um "app" cadastrado no painel dela.
              É grátis, leva uns minutos e quem precisa fazer é você, logado na sua conta. Depois disso, o botão abre a janela de autorização direto.
            </p>
            <div className="flex flex-wrap gap-2">
              {app.links.map((l) => (
                <a key={l.url} className="btn btn-ghost !px-3 !py-1.5 text-xs" href={l.url} target="_blank" rel="noreferrer">
                  {l.label}<ExternalLink className="h-3.5 w-3.5" />
                </a>
              ))}
            </div>
            <ol className="list-decimal space-y-1.5 pl-5 text-slate-300">
              {app.steps.map((s) => <li key={s}>{s}</li>)}
            </ol>
            <div>
              <p className="mb-1 text-xs uppercase tracking-wider text-slate-400">Endereço de retorno (cole no app da plataforma)</p>
              <div className="flex items-center gap-2 rounded-lg border border-slate-700/60 bg-slate-900/60 px-3 py-2">
                <code className="min-w-0 flex-1 break-all text-cyan-200">{app.redirect_uri}</code>
                <CopyBtn text={app.redirect_uri} />
              </div>
            </div>
            {app.source === 'env' ? (
              <p className="rounded-lg bg-slate-900/60 p-3 text-slate-300">As chaves já estão no arquivo .env. Reinicie o ClipForge se acabou de colocar.</p>
            ) : !canEdit ? (
              <p className="rounded-lg bg-amber-950/40 p-3 text-amber-100">Só a conta administradora deste PC pode cadastrar as chaves. Peça para ela conectar uma vez.</p>
            ) : (
              <>
                <Field label={app.id_label}>
                  <input className="field font-mono" value={cid} onChange={(e) => setCid(e.target.value)} autoComplete="off" spellCheck={false}
                    placeholder={app.client_id_hint ? `Salvo: ${app.client_id_hint}` : ''} />
                </Field>
                <Field label={app.secret_label} hint="Fica cifrada só neste PC. Nunca volta para a página.">
                  <input className="field font-mono" type="password" value={sec} onChange={(e) => setSec(e.target.value)} autoComplete="new-password" spellCheck={false} />
                </Field>
                <ErrorNote error={error} />
                <div className="flex flex-wrap justify-end gap-2">
                  {app.source === 'tela' && (
                    <button className="btn btn-ghost" onClick={() => window.confirm('Apagar as chaves salvas?') && api.deleteOAuthApp(provider).then(onClose)}>Apagar chaves</button>
                  )}
                  <button className="btn btn-primary" disabled={busy || cid.trim().length < 4 || sec.trim().length < 4} onClick={save}>
                    {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Link2 className="h-4 w-4" />}Salvar e conectar
                  </button>
                </div>
              </>
            )}
          </div>
        )}
      </div>
    </div>,
    document.body,
  )
}

export function AccountsPanel({ only, title = 'Contas vinculadas', platforms, reload }: {
  only: string[]; title?: string; platforms: Platform[]; reload: () => void
}) {
  const [keys, setKeys] = useState<string | null>(null)
  const list = platforms.filter((p) => only.includes(p.id))
  return (
    <Card title={title} icon={<Link2 className="h-5 w-5" />}>
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {list.map((p) => (
          <div key={p.id} className="rounded-xl border border-slate-700/60 bg-slate-900/40 p-4">
            <div className="flex flex-wrap items-center gap-3">
              <NetBadge id={p.id} />
              <div className="min-w-0 flex-1">
                <p className="font-semibold">{p.label}</p>
                <p className="text-xs text-slate-400">{p.accounts.length ? `${p.accounts.length} conta(s) vinculada(s)` : p.publish ? 'Não vinculado' : p.provider ? 'Vínculo pela conta Meta' : 'Exportação manual'}</p>
              </div>
              <ConnectButton p={p} onChange={reload} compact />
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
            <p className="mt-3 text-xs leading-relaxed text-slate-400">
              {p.help}
              {p.provider && p.configured && (
                <> <button className="text-cyan-300/80 underline-offset-2 hover:underline" onClick={() => setKeys(p.provider)}>Chaves do app</button></>
              )}
            </p>
          </div>
        ))}
      </div>
      {keys && <AppWizard provider={keys} onClose={() => { setKeys(null); reload() }} onSaved={() => { setKeys(null); reload() }} />}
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
