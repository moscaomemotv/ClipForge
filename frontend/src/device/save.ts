/** Salva o video no aparelho: no celular abre o menu de compartilhar ("Salvar vídeo" vai para a galeria). */
export async function saveVideo(blob: Blob, name: string) {
  const file = new File([blob], name, { type: blob.type || 'video/mp4' })
  const nav = navigator as any
  if (nav.canShare?.({ files: [file] }) && /android|iphone|ipad|ipod/i.test(navigator.userAgent)) {
    try { await nav.share({ files: [file], title: name }); return 'shared' } catch (e: any) { if (e?.name === 'AbortError') return 'canceled' }
  }
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a'); a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
  return 'downloaded'
}
