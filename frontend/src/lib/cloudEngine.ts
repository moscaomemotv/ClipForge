import { useCallback, useEffect, useState } from 'react'
import { runMode } from './api'

/** waking = ligando (a nuvem desliga quando ninguem usa) | ready | off = nao respondeu */
export type CloudState = 'waking' | 'ready' | 'off'

async function ping(): Promise<CloudState> {
  try {
    const res = await fetch('/api/ping', { cache: 'no-store', signal: AbortSignal.timeout(110_000) })
    if (res.ok) return (await res.json()).cloud ? 'ready' : 'off'
    return res.status >= 500 || res.status === 429 ? 'waking' : 'off'
  } catch (e) {
    return e instanceof SyntaxError ? 'off' : 'waking'   // SyntaxError: veio a pagina do site, nao o motor
  }
}

/** Acorda a nuvem assim que o site abre e avisa quando ela esta pronta. */
export function useCloudState(active: boolean): { state: CloudState; retry: () => void } {
  const enabled = active && runMode() === 'cloud'
  const [state, setState] = useState<CloudState>(enabled ? 'waking' : 'ready')
  const [round, setRound] = useState(0)
  useEffect(() => {
    if (!enabled) return
    let alive = true
    ;(async () => {
      for (let i = 0; i < 4; i++) {
        const s = await ping()
        if (!alive) return
        if (s !== 'waking') { setState(s); return }
        await new Promise((r) => setTimeout(r, 3000))
        if (!alive) return
      }
      setState('off')
    })()
    return () => { alive = false }
  }, [enabled, round])
  const retry = useCallback(() => { setState('waking'); setRound((n) => n + 1) }, [])
  return { state, retry }
}
