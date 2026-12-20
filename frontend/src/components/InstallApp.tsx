import { useEffect, useState } from 'react'
import { Download, Share, X } from 'lucide-react'

/** Botao "Instalar app" (PC e Android) e dica para iPhone (Compartilhar > Adicionar a Tela de Inicio). */
export function InstallApp() {
  const [prompt, setPrompt] = useState<any>(null)
  const [hidden, setHidden] = useState(() => localStorage.getItem('clipforge.installHidden') === '1')
  const standalone = matchMedia('(display-mode: standalone)').matches || (navigator as any).standalone
  const ios = /iphone|ipad|ipod/i.test(navigator.userAgent)

  useEffect(() => {
    const onPrompt = (e: Event) => { e.preventDefault(); setPrompt(e) }
    const onInstalled = () => setPrompt(null)
    window.addEventListener('beforeinstallprompt', onPrompt)
    window.addEventListener('appinstalled', onInstalled)
    return () => { window.removeEventListener('beforeinstallprompt', onPrompt); window.removeEventListener('appinstalled', onInstalled) }
  }, [])

  if (standalone || hidden || (!prompt && !(ios && window.isSecureContext))) return null
  const close = () => { localStorage.setItem('clipforge.installHidden', '1'); setHidden(true) }

  return (
    <div className="glass flex flex-wrap items-center gap-3 px-4 py-3 text-sm">
      <img src="/icons/icon-192.png" alt="" className="h-10 w-10 rounded-xl" />
      <div className="min-w-0 flex-1">
        <p className="font-semibold">Instale o ClipForge como app</p>
        <p className="text-xs text-slate-400">
          {prompt ? 'Abre em janela própria, com ícone na área de trabalho ou na tela inicial.'
            : <>No iPhone: toque em <Share className="inline h-3.5 w-3.5" /> Compartilhar e depois em <b>Adicionar à Tela de Início</b>.</>}
        </p>
      </div>
      {prompt && (
        <button className="btn btn-primary" onClick={async () => { prompt.prompt(); await prompt.userChoice; setPrompt(null) }}>
          <Download className="h-4 w-4" />Instalar
        </button>
      )}
      <button className="text-slate-500 hover:text-slate-200" title="Não mostrar de novo" onClick={close}><X className="h-4 w-4" /></button>
    </div>
  )
}
