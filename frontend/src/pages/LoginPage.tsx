import { useEffect, useState } from 'react'
import { ArrowLeft, AudioLines, Captions, Eye, EyeOff, FileVideo, Loader2, Mail, MonitorPlay, Scissors, Smartphone } from 'lucide-react'
import { api, engineBase, runMode, type AuthConfig, type User } from '../lib/api'
import type { CloudState } from '../lib/cloudEngine'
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

const OTHERS = [
  { id: 'facebook', label: 'Facebook' },
  { id: 'x', label: 'X' },
]

const FEATURES = [
  { icon: Scissors, text: 'Cortes virais em 9:16, com o rosto sempre no quadro' },
  { icon: Captions, text: 'Legendas em português, palavra por palavra' },
  { icon: AudioLines, text: 'Silêncios fora, cor corrigida e áudio masterizado' },
  { icon: FileVideo, text: 'Roteiro que vira vídeo narrado' },
]

/** Amostra do resultado: um corte vertical com a legenda andando palavra por palavra. */
function ClipSample() {
  const words = ['ESSE', 'CORTE', 'SAIU', 'SOZINHO']
  const [on, setOn] = useState(0)
  useEffect(() => {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const t = setInterval(() => setOn((i) => (i + 1) % words.length), 520)
    return () => clearInterval(t)
  }, [])
  return (
    <div aria-hidden className="relative aspect-[9/16] w-44 shrink-0 overflow-hidden rounded-2xl border border-white/10 bg-gradient-to-b from-slate-700 to-slate-950">
      <div className="absolute left-1/2 top-[24%] h-16 w-16 -translate-x-1/2 rounded-full bg-slate-400/60" />
      <div className="absolute left-1/2 top-[46%] h-40 w-36 -translate-x-1/2 rounded-t-[4rem] bg-slate-500/50" />
      <p className="absolute inset-x-3 top-[62%] text-center text-2xl leading-[1.05]"
        style={{ fontFamily: 'Montserrat Black, sans-serif', textShadow: '0 2px 0 #000, 0 0 10px #000' }}>
        {words.map((w, i) => <span key={w} className="mx-0.5 inline-block" style={{ color: i === on ? '#facc15' : '#fff' }}>{w}</span>)}
      </p>
      <div className="absolute inset-x-0 bottom-0 h-1 bg-white/15">
        <div className="h-full bg-cyan-300 transition-[width] duration-500" style={{ width: `${((on + 1) / words.length) * 100}%` }} />
      </div>
    </div>
  )
}

type Mode = 'password' | 'link' | 'phone'

export function LoginPage({ cfg, cloud = 'ready', onRetry, onLogged, onBrowser }: {
  cfg: AuthConfig | null; cloud?: CloudState; onRetry?: () => void
  onLogged: (u: User) => void; onBrowser?: () => void
}) {
  const [mode, setMode] = useState<Mode>('password')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const [code, setCode] = useState('')
  const [sentTo, setSentTo] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(new URLSearchParams(location.search).get('auth_error'))
  const p = cfg?.providers ?? {}
  const others = OTHERS.filter((o) => p[o.id] === true)
  const viaPc = runMode() === 'pc'

  // Entrou em outra aba (link do e-mail ou motor do PC): esta aba percebe e entra tambem.
  const waiting = viaPc || (mode === 'link' && !!sentTo)
  useEffect(() => {
    if (!waiting) return
    const t = setInterval(() => { api.authConfig().then((c) => { if (c.user) done(c.user) }).catch(() => {}) }, 2500)
    return () => clearInterval(t)
  }, [waiting])

  function done(u: User) {
    history.replaceState(null, '', location.pathname + location.hash)
    onLogged(u)
  }
  function go(m: Mode) { setMode(m); setSentTo(null); setCode(''); setError(null) }
  async function run(e: React.FormEvent, fn: () => Promise<void>) {
    e.preventDefault(); setError(null); setBusy(true)
    try { await fn() } catch (err: any) {
      setError(err instanceof TypeError ? 'Sem conexão. Confira a internet e tente de novo.' : err.message)
    } finally { setBusy(false) }
  }
  const enter = (e: React.FormEvent) => run(e, async () => done((await api.passwordLogin(email.trim(), password)).user))
  const send = (e: React.FormEvent) => run(e, async () => {
    const r = await api.sendCode(mode === 'phone' ? { phone } : { email: email.trim() })
    setSentTo(r.sent_to)
  })
  const verify = (e: React.FormEvent) => run(e, async () =>
    done((await api.verifyCode(mode === 'phone' ? { phone: sentTo! } : { email: sentTo! }, code)).user))
  const spin = busy && <Loader2 className="h-4 w-4 animate-spin" />

  let form: React.ReactNode
  if (viaPc) {
    form = (
      <div className="grid gap-4 text-sm text-slate-300">
        <p>Você está usando a força do seu PC. Entre na aba que abrir e volte: esta página continua sozinha.</p>
        <a className="btn btn-primary" href={engineBase() + '/'} target="_blank" rel="noreferrer">Entrar no ClipForge do PC</a>
      </div>
    )
  } else if (cloud === 'off') {
    form = (
      <div className="grid gap-4 text-sm text-slate-300">
        <p>A nuvem não respondeu agora, então não dá para entrar na conta. Você ainda pode cortar, legendar e tirar silêncios direto no navegador.</p>
        {onBrowser && <button className="btn btn-primary" onClick={onBrowser}>Editar no navegador</button>}
        <button className="btn btn-ghost" onClick={onRetry}>Tentar de novo</button>
      </div>
    )
  } else if (sentTo) {
    const link = mode === 'link'
    form = (
      <form onSubmit={verify} className="grid gap-4">
        <button type="button" onClick={() => go(mode)} className="flex items-center gap-1.5 justify-self-start text-sm text-slate-400 hover:text-slate-100">
          <ArrowLeft className="h-4 w-4" />Voltar
        </button>
        {link ? (
          <div className="text-sm text-slate-300">
            <p className="text-base font-semibold text-slate-100">Abra o e-mail enviado para {sentTo}</p>
            <p className="mt-2">Toque no link <b>neste mesmo navegador</b>. Esta página entra sozinha. Se não chegar em um minuto, olhe o spam.</p>
          </div>
        ) : <p className="text-sm text-slate-300">Digite o código enviado para <b>{sentTo}</b>.</p>}
        <label className="grid gap-1.5 text-sm text-slate-300">{link ? 'Se o e-mail trouxe um código, digite aqui' : 'Código'}
          <input className="field !py-3 text-center font-mono text-xl tracking-[.3em]" autoFocus={!link} inputMode="numeric"
            autoComplete="one-time-code" maxLength={10} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))} />
        </label>
        <button className={`btn ${link ? 'btn-ghost' : 'btn-primary'}`} disabled={busy || code.length < 4}>{spin}Entrar com o código</button>
      </form>
    )
  } else {
    form = (
      <>
        <form onSubmit={mode === 'password' ? enter : send} className="grid gap-4">
          {mode === 'phone' ? (
            <label className="grid gap-1.5 text-sm text-slate-300">Celular com DDD
              <input className="field !py-3" required type="tel" autoComplete="tel" placeholder="11 91234-5678" value={phone} onChange={(e) => setPhone(e.target.value)} />
            </label>
          ) : (
            <label className="grid gap-1.5 text-sm text-slate-300">E-mail
              <input className="field !py-3" required type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} />
            </label>
          )}
          {mode === 'password' && (
            <label className="grid gap-1.5 text-sm text-slate-300">Senha
              <span className="relative">
                <input className="field !py-3 !pr-12" required type={show ? 'text' : 'password'} autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
                <button type="button" aria-label={show ? 'Esconder senha' : 'Mostrar senha'} onClick={() => setShow((v) => !v)}
                  className="absolute inset-y-0 right-0 grid w-11 place-items-center text-slate-400 hover:text-slate-100">
                  {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </span>
            </label>
          )}
          <button className="btn btn-primary !py-3" disabled={busy}>
            {spin}{mode === 'password' ? 'Entrar' : mode === 'link' ? 'Enviar link de entrada' : 'Receber código por SMS'}
          </button>
        </form>
        <div className="mt-4 grid gap-1 text-sm">
          {mode === 'password'
            ? <button className="flex min-h-10 items-center gap-2 text-left text-cyan-200 hover:text-cyan-100" onClick={() => go('link')}><Mail className="h-4 w-4 shrink-0" />Primeira vez ou esqueci a senha: entrar com link por e-mail</button>
            : <button className="flex min-h-10 items-center gap-2 text-left text-cyan-200 hover:text-cyan-100" onClick={() => go('password')}><ArrowLeft className="h-4 w-4" />Entrar com senha</button>}
          {p.phone && mode !== 'phone' && <button className="flex min-h-10 items-center gap-2 text-left text-cyan-200 hover:text-cyan-100" onClick={() => go('phone')}><Smartphone className="h-4 w-4" />Entrar pelo celular</button>}
        </div>
        {(p.google || p.apple || others.length > 0) && (
          <div className="mt-5 grid gap-2 border-t border-white/10 pt-5">
            {p.google && <a href={api.loginUrl('google')} className="btn !bg-white !py-3 !text-slate-900 hover:!bg-slate-100"><GoogleIcon />Continuar com Google</a>}
            {p.apple && <a href={api.loginUrl('apple')} className="btn !bg-black !py-3 !text-white ring-1 ring-white/20"><AppleIcon />Continuar com Apple</a>}
            {others.map((o) => <a key={o.id} href={api.loginUrl(o.id)} className="btn btn-ghost !py-3">Continuar com {o.label}</a>)}
          </div>
        )}
      </>
    )
  }

  return (
    <div className="relative z-10 grid min-h-full place-items-center p-4 sm:p-8">
      <div className="grid w-full max-w-5xl items-center gap-10 lg:grid-cols-[1fr_26rem] lg:gap-16">
        <section className="order-2 hidden items-center gap-8 sm:flex lg:order-1">
          <ClipSample />
          <div>
            <h1 className="font-hud text-5xl leading-[.95] tracking-wide text-white xl:text-6xl">Do vídeo bruto ao post pronto</h1>
            <ul className="mt-6 grid gap-3 text-sm text-slate-300">
              {FEATURES.map((f) => <li key={f.text} className="flex gap-3"><f.icon className="mt-0.5 h-4 w-4 shrink-0 text-cyan-300" />{f.text}</li>)}
            </ul>
          </div>
        </section>

        <section className="glass order-1 w-full p-6 sm:p-8 lg:order-2">
          <div className="mb-7 flex items-center gap-3">
            <img src="/logo.svg" alt="" className="h-11 w-11" />
            <p className="font-hud text-3xl leading-none tracking-widest neon-text">CLIPFORGE</p>
          </div>
          {form}
          <ErrorNote error={error} />
          {cloud === 'waking' && !viaPc && (
            <p role="status" className="mt-5 flex items-start gap-2 text-sm text-slate-400">
              <Loader2 className="mt-0.5 h-4 w-4 shrink-0 animate-spin text-cyan-300" />
              Ligando a nuvem. Ela descansa quando ninguém usa e pode levar até um minuto para voltar.
            </p>
          )}
          {onBrowser && cloud !== 'off' && (
            <button onClick={onBrowser} className="mt-5 flex w-full items-center gap-3 border-t border-white/10 pt-5 text-left text-sm text-slate-400 hover:text-slate-100">
              <MonitorPlay className="h-5 w-5 shrink-0" />
              <span><b className="font-semibold text-slate-200">Usar sem conta</b><br />Cortes, legendas e silêncios, tudo neste aparelho</span>
            </button>
          )}
        </section>
      </div>
    </div>
  )
}
