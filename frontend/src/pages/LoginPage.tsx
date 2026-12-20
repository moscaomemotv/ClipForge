import { useEffect, useState } from 'react'
import { KeyRound, Loader2, Lock, Mail, ShieldCheck, Smartphone } from 'lucide-react'
import { api, engineBase, type AuthConfig, type User } from '../lib/api'
import { ErrorNote } from '../components/ui'

function GoogleIcon() {
  return (
    <svg viewBox="0 0 48 48" className="h-5 w-5" aria-hidden>
      <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" />
      <path fill="#FF3D00" d="m6.3 14.7 6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
      <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z" />
      <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" />
    </svg>
  )
}

function AppleIcon() {
  return (
    <svg viewBox="0 0 24 24" className="h-5 w-5 fill-current" aria-hidden>
      <path d="M16.37 12.6c-.02-2.2 1.8-3.26 1.88-3.31-1.03-1.5-2.62-1.7-3.18-1.73-1.35-.14-2.64.8-3.33.8-.69 0-1.74-.78-2.87-.76-1.47.02-2.83.86-3.59 2.18-1.53 2.66-.39 6.59 1.1 8.75.73 1.05 1.6 2.24 2.73 2.2 1.1-.05 1.51-.71 2.84-.71 1.32 0 1.7.71 2.86.69 1.18-.02 1.93-1.07 2.65-2.13.84-1.22 1.18-2.4 1.2-2.46-.03-.01-2.3-.88-2.32-3.52zM14.2 6.13c.6-.73 1.01-1.75.9-2.76-.87.04-1.92.58-2.54 1.31-.56.64-1.05 1.67-.92 2.66.97.08 1.96-.49 2.56-1.21z" />
    </svg>
  )
}

const SOCIAL = [
  { id: 'facebook', label: 'Instagram / Facebook', badge: 'IG', title: 'Entrar com a conta Meta (Instagram/Facebook)',
    bg: 'linear-gradient(135deg,#833ab4,#e1306c 50%,#1877f2)' },
  { id: 'tiktok', label: 'TikTok', badge: 'TT', title: 'Entrar com o TikTok', bg: 'linear-gradient(135deg,#111,#25f4ee33)' },
  { id: 'x', label: 'X', badge: 'X', title: 'Entrar com o X (Twitter)', bg: '#000' },
]

export function LoginPage({ cfg, onLogged }: { cfg: AuthConfig; onLogged: (u: User) => void }) {
  const [mode, setMode] = useState<'phone' | 'email'>(cfg.providers?.phone ? 'phone' : 'email')
  const [value, setValue] = useState('')
  const [code, setCode] = useState('')
  const [sentTo, setSentTo] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(new URLSearchParams(location.search).get('auth_error'))
  const p = cfg.providers || {}
  // o login cria um cookie do proprio motor; na versao publicada (Vercel) ele precisa ser feito no PC
  const remote = engineBase() !== ''
  const target = mode === 'phone' ? { phone: value } : { email: value }
  const [viaLink, setViaLink] = useState(false)

  // Site da Vercel: o login e feito no motor do PC (outra aba); esta pagina percebe e entra sozinha.
  useEffect(() => {
    if (!remote) return
    const t = setInterval(() => {
      api.authConfig().then((c) => { if (c.user) onLogged(c.user) }).catch(() => {})
    }, 2500)
    return () => clearInterval(t)
  }, [remote])

  // Entrou pelo link do e-mail em outra aba: esta aba percebe e entra tambem.
  useEffect(() => {
    if (!sentTo || !viaLink) return
    const t = setInterval(() => {
      api.authConfig().then((c) => { if (c.user) { history.replaceState(null, '', location.pathname + location.hash); onLogged(c.user) } }).catch(() => {})
    }, 2500)
    return () => clearInterval(t)
  }, [sentTo, viaLink])

  async function send(e: React.FormEvent) {
    e.preventDefault(); setError(null); setBusy(true)
    try { const r = await api.sendCode(target); setViaLink(!!r.link); setSentTo(r.sent_to); setCode('') } catch (err: any) { setError(err.message) } finally { setBusy(false) }
  }
  async function verify(e: React.FormEvent) {
    e.preventDefault(); setError(null); setBusy(true)
    try {
      const r = await api.verifyCode(mode === 'phone' ? { phone: sentTo! } : { email: sentTo! }, code)
      history.replaceState(null, '', location.pathname + location.hash)
      onLogged(r.user)
    } catch (err: any) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <div className="relative z-10 grid min-h-full place-items-center p-4">
      <div className="glass glass-hud w-full max-w-md p-7">
        <div className="mb-6 flex items-center gap-3">
          <img src="/logo.svg" className="h-12 w-12" />
          <div>
            <p className="font-hud text-3xl leading-none tracking-widest neon-text">CLIPFORGE</p>
            <p className="text-xs text-slate-400">Entre para usar as áreas YouTube e Redes Sociais</p>
          </div>
        </div>

        {remote ? (
          <div className="rounded-xl border border-amber-400/30 bg-amber-950/30 p-4 text-sm text-amber-100">
            Por segurança, o login fica guardado no motor do seu PC (cookie protegido, sem tokens no navegador).
            Clique abaixo, entre na aba que abrir e volte para cá: esta página entra sozinha.
            <a className="btn btn-primary mt-3 w-full" href={engineBase() + '/'} target="_blank" rel="noreferrer">Entrar pelo motor do PC</a>
            <p className="mt-3 flex items-center gap-2 text-xs text-amber-200/80">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />Esperando o login...
            </p>
            <p className="mt-2 text-xs text-amber-200/70">
              Se não entrar sozinho (Firefox, Safari, Brave ou janela anônima bloqueiam esse cookie), use o ClipForge
              direto em <a className="underline" href={engineBase() + '/'}>{engineBase()}</a>.
            </p>
          </div>
        ) : (
          <>
            <div className="grid gap-2.5">
              <a href={api.loginUrl('google')} aria-disabled={p.google === false}
                className={`btn w-full !bg-white !text-slate-900 hover:!bg-slate-100 ${p.google === false ? 'pointer-events-none opacity-40' : ''}`}>
                <GoogleIcon />Continuar com Google
              </a>
              <a href={api.loginUrl('apple')} aria-disabled={p.apple === false}
                className={`btn w-full !bg-black !text-white ring-1 ring-white/20 hover:!bg-neutral-900 ${p.apple === false ? 'pointer-events-none opacity-40' : ''}`}>
                <AppleIcon />Continuar com Apple
              </a>
              <p className="mt-1 text-center text-[11px] uppercase tracking-widest text-slate-500">ou crie sua conta com uma rede social</p>
              <div className="grid grid-cols-3 gap-2">
                {SOCIAL.map((s) => (
                  <a key={s.id} href={api.loginUrl(s.id)} title={s.title}
                    className={`btn !px-2 text-xs text-white ring-1 ring-white/15 hover:brightness-110 ${p[s.id] === false ? 'pointer-events-none opacity-40' : ''}`}
                    style={{ background: s.bg }}>
                    <span className="font-hud text-base tracking-wider">{s.badge}</span>{s.label}
                  </a>
                ))}
              </div>
              <p className="text-[11px] text-slate-500">Instagram entra pela conta Meta (Facebook). O Kwai não oferece login para outros apps. Entrar com uma rede só cria sua conta no ClipForge; para publicar nela, vincule depois na área Redes Sociais.</p>
              {(p.google === false || p.apple === false) && (
                <p className="text-[11px] text-slate-500">Botões apagados ainda não foram ativados no Supabase (veja o README).</p>
              )}
            </div>

            <div className="my-5 flex items-center gap-3 text-xs uppercase tracking-widest text-slate-500">
              <span className="h-px flex-1 bg-slate-700" />ou com código<span className="h-px flex-1 bg-slate-700" />
            </div>

            <div className="mb-3 grid grid-cols-2 gap-1 rounded-xl bg-slate-900/60 p-1 text-sm">
              {([['phone', 'Telefone', Smartphone, p.phone], ['email', 'E-mail', Mail, p.email]] as const).map(([id, label, Icon, on]) => (
                <button key={id} onClick={() => { setMode(id); setSentTo(null); setValue(''); setError(null) }}
                  className={`flex items-center justify-center gap-2 rounded-lg py-2 ${mode === id ? 'bg-cyan-400/15 text-cyan-100' : 'text-slate-400'} ${on === false ? 'opacity-50' : ''}`}>
                  <Icon className="h-4 w-4" />{label}
                </button>
              ))}
            </div>

            {!sentTo ? (
              <form onSubmit={send} className="grid gap-3">
                <input className="field" required autoComplete={mode === 'phone' ? 'tel' : 'email'} value={value}
                  type={mode === 'phone' ? 'tel' : 'email'} inputMode={mode === 'phone' ? 'tel' : 'email'}
                  placeholder={mode === 'phone' ? 'DDD + número (ex.: 11 91234-5678)' : 'voce@email.com'}
                  onChange={(e) => setValue(e.target.value)} />
                <button className="btn btn-primary" disabled={busy || !value}>
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <KeyRound className="h-4 w-4" />}
                  {mode === 'phone' ? 'Receber código por SMS' : 'Receber link de entrada por e-mail'}
                </button>
              </form>
            ) : (
              <form onSubmit={verify} className="grid gap-3">
                {viaLink ? (
                  <div className="rounded-xl border border-cyan-400/25 bg-cyan-950/30 p-3 text-sm text-cyan-50">
                    <p className="flex items-center gap-2 font-semibold"><Mail className="h-4 w-4" />Confira o e-mail enviado para {sentTo}</p>
                    <p className="mt-1 text-cyan-100/80">Clique em <b>Sign in</b> no e-mail, <b>neste mesmo navegador</b>. Esta tela entra sozinha assim que você clicar.</p>
                    <p className="mt-2 flex items-center gap-2 text-xs text-cyan-100/60"><Loader2 className="h-3.5 w-3.5 animate-spin" />Aguardando o clique no link… (veja também o spam)</p>
                  </div>
                ) : <p className="text-sm text-slate-300">Digite o código enviado para <b>{sentTo}</b>.</p>}
                {viaLink && <p className="text-xs text-slate-400">Se o e-mail trouxer um código de números, digite aqui:</p>}
                <input className="field text-center font-mono text-2xl tracking-[.4em]" autoFocus={!viaLink} required inputMode="numeric"
                  autoComplete="one-time-code" maxLength={10} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))} />
                <button className="btn btn-primary" disabled={busy || code.length < 4}>
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Lock className="h-4 w-4" />}Entrar
                </button>
                <button type="button" className="text-xs text-slate-400 hover:text-cyan-200" onClick={() => setSentTo(null)}>Trocar {mode === 'phone' ? 'número' : 'e-mail'} ou reenviar</button>
              </form>
            )}
          </>
        )}
        <ErrorNote error={error} />
        <p className="mt-5 flex items-start gap-2 text-[11px] leading-relaxed text-slate-500">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
          Sua sessão é um cookie protegido (httpOnly) que o JavaScript da página não consegue ler. Tokens do Google, YouTube,
          Instagram e TikTok ficam criptografados no seu PC, nunca no navegador.
        </p>
      </div>
    </div>
  )
}
