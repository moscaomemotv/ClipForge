import type { ReactNode } from 'react'
import { ChevronDown } from 'lucide-react'

/** Cartao de escolha (um ligado por vez, ou liga/desliga quando usado sozinho). */
export function Choice({ on, onClick, title, desc, icon, disabled }: {
  on: boolean; onClick: () => void; title: string; desc?: string; icon?: ReactNode; disabled?: boolean
}) {
  return (
    <button type="button" aria-pressed={on} disabled={disabled} onClick={onClick}
      className={`flex items-start gap-3 rounded-xl border p-3.5 text-left transition disabled:opacity-40
        ${on ? 'border-cyan-400/70 bg-cyan-400/10' : 'border-slate-700/60 hover:border-slate-500'}`}>
      {icon && <span className={`mt-0.5 shrink-0 ${on ? 'text-cyan-300' : 'text-slate-500'}`}>{icon}</span>}
      <span>
        <span className={`block text-sm font-semibold ${on ? 'text-cyan-100' : 'text-slate-200'}`}>{title}</span>
        {desc && <span className="mt-0.5 block text-xs text-slate-400">{desc}</span>}
      </span>
    </button>
  )
}

/** Ajustes finos: ficam fechados para a tela mostrar so o necessario. */
export function Advanced({ children, title = 'Ajustes avançados' }: { children: ReactNode; title?: string }) {
  return (
    <details className="group">
      <summary className="flex cursor-pointer list-none items-center gap-2 rounded-xl px-2 py-2 text-sm font-semibold text-slate-300 hover:text-cyan-100">
        <ChevronDown className="h-4 w-4 transition group-open:rotate-180" />{title}
      </summary>
      <div className="mt-3 grid gap-5">{children}</div>
    </details>
  )
}
