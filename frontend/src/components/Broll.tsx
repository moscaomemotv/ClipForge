import { Clapperboard, Film, ImageIcon, Sparkles } from 'lucide-react'
import { fmtTime, type BrollEvent, type BrollInfo } from '../lib/api'
import { Card, Field, Range, Toggle } from './ui'

export type BrollCfg = { enabled: boolean; density: number; mode: string; online: boolean; cards: boolean; sfx: boolean; motion: boolean; volume: number
  visual?: boolean; ai?: boolean }

export const BROLL_DEFAULT: BrollCfg = { enabled: false, density: 0.6, mode: 'auto', online: false, cards: true, sfx: true, motion: true, volume: 0.55 }

const SOURCE: Record<string, string> = { biblioteca: 'sua biblioteca', pexels: 'Pexels', openverse: 'Openverse', gerado: 'cartão gerado', ia: 'figura por IA' }

/** Painel "Imagens e efeitos pela fala": o que é dito no vídeo escolhe b-roll, motion e efeito sonoro. */
export function BrollPanel({ cfg, onChange, info, styleHint }: { cfg: BrollCfg; onChange: (c: BrollCfg) => void; info: BrollInfo | null; styleHint?: string }) {
  const set = (k: keyof BrollCfg, v: any) => onChange({ ...cfg, [k]: v })
  return (
    <Card title="Imagens e efeitos pela fala" icon={<Clapperboard className="h-5 w-5" />}
      right={<input type="checkbox" checked={cfg.enabled} onChange={(e) => set('enabled', e.target.checked)} />}>
      <p className="mb-3 text-sm text-slate-400">
        O ClipForge transcreve o áudio e, no segundo exato em que você fala de dinheiro, oferta, prazo, problema, solução, clientes ou
        chama para o link, entra uma imagem ou um cartão animado, um zoom e o efeito sonoro do tema. Ideal para vídeo de marketing.
        {styleHint && <span className="text-cyan-200"> {styleHint}</span>}
      </p>
      <div className={`grid gap-3 md:grid-cols-2 ${cfg.enabled ? '' : 'pointer-events-none opacity-40'}`}>
        <div className="grid gap-2">
          <Range label="Quantidade de imagens" value={cfg.density} min={0.1} max={1} step={0.05} onChange={(v) => set('density', v)} />
          <Field label="Como as imagens aparecem">
            <select className="field" value={cfg.mode} onChange={(e) => set('mode', e.target.value)}>
              <option value="auto">Automático (fotos em tela cheia, números e chamadas em cartão)</option>
              <option value="full">Tela cheia (b-roll clássico, a voz continua)</option>
              <option value="card">Janela/cartão (seu rosto continua aparecendo)</option>
            </select>
          </Field>
          <Range label="Volume dos efeitos do tema" value={cfg.volume} min={0.1} max={1.2} step={0.05} onChange={(v) => set('volume', v)} />
        </div>
        <div className="grid content-start gap-0.5">
          <Toggle label="Efeitos sonoros pelo tema" hint="Caixa registradora no dinheiro, relógio no prazo, alerta na urgência, clique no link..." checked={cfg.sfx} onChange={(v) => set('sfx', v)} />
          <Toggle label="Motions na palavra" hint="Punch-in de zoom na ênfase e tremida em problema/urgência" checked={cfg.motion} onChange={(v) => set('motion', v)} />
          {cfg.ai !== undefined && <Toggle label="Desenhar figuras por IA para o que é dito" hint={info?.local_ai?.image.problem ?? 'Grátis, no próprio computador. Serve para qualquer assunto.'} checked={cfg.ai} onChange={(v) => set('ai', v)} />}
          <Toggle label="Cartões animados quando faltar imagem" hint="Ícone + palavra/valor (R$ 97, 50%, LINK DA BIO) no estilo HUD" checked={cfg.cards} onChange={(v) => set('cards', v)} />
          <Toggle label="Buscar imagens grátis na internet" hint={info?.pexels ? 'Pexels (vídeos e fotos, sua chave grátis) quando não houver na biblioteca.' : 'Openverse (fotos Creative Commons, sem chave). Com CLIPFORGE_PEXELS_API_KEY no .env usa vídeos do Pexels.'} checked={cfg.online} onChange={(v) => set('online', v)} />
        </div>
      </div>
      <p className="mt-3 flex items-start gap-2 text-xs text-slate-500">
        <ImageIcon className="mt-0.5 h-3.5 w-3.5 shrink-0" />
        <span>Sua biblioteca: {info ? `${info.library} arquivos (${info.library_videos} vídeos)` : '...'} em <code>assets/broll</code>. Crie pastas por tema
          ({info ? Object.keys(info.topics).slice(0, 8).join(', ') : 'dinheiro, crescimento, cliente...'}) ou dê nomes descritivos aos arquivos
          (ex.: <code>dinheiro/notas-de-cem.jpg</code>, <code>celular-app.mp4</code>). Eles têm prioridade sobre a internet.</span>
      </p>
    </Card>
  )
}

/** Linha do tempo do que foi escolhido (frase -> tema -> visual/som). */
export function BrollTimeline({ events }: { events?: BrollEvent[] }) {
  if (!events?.length) return null
  return (
    <div className="mt-4">
      <p className="label mb-2 flex items-center gap-2"><Sparkles className="h-3.5 w-3.5" />Imagens e efeitos pela fala ({events.length})</p>
      <div className="grid max-h-72 gap-1.5 overflow-y-auto pr-1">
        {events.map((e) => (
          <div key={e.t} className="flex items-start gap-3 rounded-lg bg-slate-900/50 px-3 py-2 text-xs">
            <span className="font-mono text-cyan-200">{fmtTime(e.t)}</span>
            <div className="min-w-0 flex-1">
              <p className="font-semibold text-slate-100">{e.label} <span className="font-normal text-slate-400">· {e.topic_label}</span></p>
              <p className="truncate text-slate-500" title={e.phrase}>“{e.phrase}”</p>
              {e.credit && <p className="truncate text-slate-600">{e.credit}</p>}
            </div>
            <span className="flex shrink-0 flex-col items-end gap-0.5 text-slate-400">
              <span className="flex items-center gap-1"><Film className="h-3 w-3" />{!e.display ? 'só efeito' : `${e.display === 'full' ? 'tela cheia' : 'cartão'} · ${SOURCE[e.source ?? ''] ?? e.source}`}</span>
              {e.sfx && <span>som: {e.sfx}{e.motion ? ` · ${e.motion === 'shake' ? 'tremida' : 'zoom'}` : ''}</span>}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}
