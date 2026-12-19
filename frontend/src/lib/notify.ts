import type { Job } from './api'

/** Pede permissao de notificacao uma vez (precisa de um clique do usuario). */
export function askNotify() {
  if ('Notification' in window && Notification.permission === 'default') Notification.requestPermission().catch(() => {})
}

const LABEL: Record<string, string> = {
  clips: 'Cortes prontos', clip_render: 'Corte re-renderizado', transcribe: 'Transcrição pronta',
  captions_render: 'Vídeo legendado pronto', autoedit: 'Auto-edição pronta',
}

function beep(ok: boolean) {
  try {
    const ctx = new AudioContext()
    const notes = ok ? [660, 880] : [330, 220]
    notes.forEach((f, i) => {
      const o = ctx.createOscillator(); const g = ctx.createGain()
      o.frequency.value = f; o.type = 'sine'; o.connect(g); g.connect(ctx.destination)
      const t = ctx.currentTime + i * 0.14
      g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.15, t + 0.02)
      g.gain.exponentialRampToValueAtTime(0.0001, t + 0.13); o.start(t); o.stop(t + 0.14)
    })
  } catch { /* sem audio */ }
}

/** Avisa quando um job termina: som + notificacao do sistema se a aba estiver em segundo plano. */
export function notifyJob(job: Job) {
  if (job.status !== 'done' && job.status !== 'error') return
  const ok = job.status === 'done'
  if (localStorage.getItem('clipforge.sound') !== 'off') beep(ok)
  if (document.visibilityState === 'visible') return
  if ('Notification' in window && Notification.permission === 'granted') {
    new Notification(ok ? (LABEL[job.kind] ?? 'Pronto') : 'Falhou', {
      body: ok ? 'Abra o ClipForge para ver o resultado.' : (job.error ?? '').slice(0, 140), icon: '/logo.svg',
    })
  }
}
