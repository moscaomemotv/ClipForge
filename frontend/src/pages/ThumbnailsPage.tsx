import { useState } from 'react'
import { Download, ImageIcon, Sparkles } from 'lucide-react'
import { api, type Media } from '../lib/api'
import { useJob } from '../lib/useJob'
import { MediaPicker } from '../components/MediaPicker'
import { Card, ErrorNote, Field, JobBar } from '../components/ui'

export function ThumbnailsPage() {
  const [media, setMedia] = useState<Media | null>(null)
  const [texts, setTexts] = useState(['', '', ''])
  const [title, setTitle] = useState('')
  const [accent, setAccent] = useState('#FFE600')
  const [font, setFont] = useState('Anton')
  const [at, setAt] = useState('')
  const [error, setError] = useState<string | null>(null)
  const job = useJob()
  const r = job.job?.status === 'done' ? job.job.result : null

  async function run() {
    if (!media) return
    setError(null)
    try {
      job.setJob(await api.thumbnails({ media_id: media.id, title, texts: texts.filter(Boolean), accent, font,
        at: at ? Number(at) : null }))
    } catch (e: any) { setError(e.message) }
  }

  return (
    <div className="grid gap-5">
      <Card title="Thumbnail viral" icon={<ImageIcon className="h-5 w-5" />}>
        <p className="mb-3 text-sm text-slate-400">O ClipForge escolhe os quadros com rosto mais nítido e expressivo e monta 3 versões no estilo das thumbs que mais performam: rosto grande + texto gigante + seta, faixa amarela inclinada e selo com número. 1280×720, prontas para o YouTube.</p>
        <MediaPicker selected={media} onSelect={setMedia} hint="Vídeo de onde sairão os quadros" />
      </Card>
      <Card title="Textos e cores" icon={<Sparkles className="h-5 w-5" />}>
        <div className="grid gap-3 md:grid-cols-2">
          <Field label="Título do vídeo (para sugerir textos)"><input className="field" value={title} onChange={(e) => setTitle(e.target.value)} /></Field>
          <Field label="Quadro exato (segundos, opcional)" hint="Vazio = escolha automática"><input className="field" inputMode="decimal" value={at} onChange={(e) => setAt(e.target.value)} /></Field>
          {texts.map((t, i) => (
            <Field key={i} label={`Texto ${i + 1} (${['impacto', 'faixa', 'selo'][i]})`}>
              <input className="field" placeholder={['GANHEI R$ 10 MIL', 'EU NÃO ACREDITEI', 'O SEGREDO DO YOUTUBE'][i]} value={t}
                onChange={(e) => setTexts(texts.map((x, k) => (k === i ? e.target.value : x)))} />
            </Field>
          ))}
          <Field label="Fonte">
            <select className="field" value={font} onChange={(e) => setFont(e.target.value)}>
              {['Anton', 'Montserrat Black', 'Bebas Neue', 'Poppins'].map((f) => <option key={f}>{f}</option>)}
            </select>
          </Field>
          <Field label="Cor de destaque"><input type="color" className="h-9 w-full rounded-lg bg-transparent" value={accent} onChange={(e) => setAccent(e.target.value)} /></Field>
        </div>
        <button className="btn btn-primary mt-4" disabled={!media || job.running} onClick={run}><Sparkles className="h-4 w-4" />Gerar 3 thumbnails</button>
        <p className="mt-2 text-xs text-slate-500">Recorte da pessoa com contorno branco: instale o pacote opcional <code>rembg</code> (veja o README).</p>
      </Card>
      <ErrorNote error={error} />
      <JobBar job={job.job} />
      {r && (
        <div className="grid gap-4 md:grid-cols-3">
          {r.thumbnails.map((t: any) => (
            <Card key={t.url}>
              <img src={t.url} className="aspect-video w-full rounded-xl object-cover" />
              <div className="mt-2 flex items-center justify-between text-xs text-slate-400">
                <span>{t.layout} · {t.t}s {t.face ? '· rosto' : ''}</span>
                <a className="btn btn-ghost !px-2.5 !py-1 text-xs" href={t.url} download><Download className="h-3.5 w-3.5" />Baixar</a>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
