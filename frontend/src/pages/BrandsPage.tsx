import { useEffect, useState } from 'react'
import { BadgeCheck, ImagePlus, Plus, Save, Trash2, X } from 'lucide-react'
import { Card, Field, Range } from '../components/ui'
import { engine } from '../lib/api'
import { FONTS, brandsApi, uploadImage, type Brand } from '../lib/templates'

const EMPTY: Partial<Brand> = {
  name: 'Nova marca', primary: '#FFFFFF', highlight: '#22D3EE', accent: '#A855F7', font: 'Montserrat Black',
  logo: null, logo_position: 'top-right', logo_opacity: 0.85, logo_size: 14, lufs: -14, handle: '',
}

/** Perfis de Marca: paleta, fonte, logo/marca d'agua e volume padrao por canal/cliente. */
export function BrandsPage() {
  const [list, setList] = useState<Brand[]>([])
  const [edit, setEdit] = useState<Partial<Brand> | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const reload = () => brandsApi.list().then(setList).catch(() => setList([]))
  useEffect(() => { reload() }, [])
  const set = (k: keyof Brand, v: any) => setEdit((e) => ({ ...e, [k]: v }))

  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_420px]">
      <Card title="Perfis de marca" icon={<BadgeCheck className="h-5 w-5" />}
        right={<button className="btn btn-primary !py-1.5" onClick={() => setEdit({ ...EMPTY })}><Plus className="h-4 w-4" />Nova</button>}>
        <p className="mb-4 text-sm text-slate-400">Salve cores, fonte, logo (marca d'água) e volume de cada canal ou cliente. Na galeria de templates, escolha a marca e tudo é aplicado em 1 clique.</p>
        {!list.length && <p className="text-sm text-slate-500">Nenhuma marca ainda.</p>}
        <div className="grid gap-3 sm:grid-cols-2">
          {list.map((b) => (
            <button key={b.id} onClick={() => setEdit(b)} className="glass flex items-center gap-3 p-3 text-left hover:border-cyan-300/50">
              <div className="grid h-14 w-14 shrink-0 place-items-center overflow-hidden rounded-xl" style={{ background: `linear-gradient(135deg, ${b.highlight}, ${b.accent})` }}>
                {b.logo ? <img src={engine(b.logo)} className="max-h-12 max-w-12 object-contain" alt="" /> : <span className="font-hud text-2xl text-slate-950">{b.name[0]}</span>}
              </div>
              <div className="min-w-0">
                <p className="truncate font-semibold">{b.name}</p>
                <p className="text-xs text-slate-400" style={{ fontFamily: b.font }}>{b.font} · {b.lufs} LUFS</p>
                <div className="mt-1 flex gap-1">{[b.primary, b.highlight, b.accent].map((c, i) => <span key={i} className="h-3 w-6 rounded" style={{ background: c }} />)}</div>
              </div>
            </button>
          ))}
        </div>
      </Card>

      {edit && (
        <Card title={edit.id ? 'Editar marca' : 'Nova marca'} right={<button className="text-slate-400 hover:text-white" onClick={() => setEdit(null)}><X className="h-4 w-4" /></button>}>
          <div className="grid gap-3">
            <Field label="Nome"><input className="field" value={edit.name ?? ''} onChange={(e) => set('name', e.target.value)} /></Field>
            <Field label="@ do canal (opcional)"><input className="field" value={edit.handle ?? ''} onChange={(e) => set('handle', e.target.value)} /></Field>
            <div className="grid grid-cols-3 gap-3">
              <Field label="Texto"><input type="color" className="field h-10 p-1" value={edit.primary} onChange={(e) => set('primary', e.target.value.toUpperCase())} /></Field>
              <Field label="Destaque"><input type="color" className="field h-10 p-1" value={edit.highlight} onChange={(e) => set('highlight', e.target.value.toUpperCase())} /></Field>
              <Field label="Apoio"><input type="color" className="field h-10 p-1" value={edit.accent} onChange={(e) => set('accent', e.target.value.toUpperCase())} /></Field>
            </div>
            <Field label="Fonte">
              <select className="field" value={edit.font} onChange={(e) => set('font', e.target.value)}>{FONTS.map((f) => <option key={f}>{f}</option>)}</select>
            </Field>
            <div className="flex items-center gap-3">
              <label className="btn btn-ghost">
                <ImagePlus className="h-4 w-4" />{edit.logo ? 'Trocar logo' : 'Enviar logo (PNG)'}
                <input type="file" accept="image/png,image/jpeg,image/webp" className="hidden"
                  onChange={async (e) => { const f = e.target.files?.[0]; if (f) { try { set('logo', await uploadImage(f)) } catch (err: any) { setMsg(err.message) } } }} />
              </label>
              {edit.logo && <><img src={engine(edit.logo)} className="h-12 max-w-24 rounded bg-white/5 object-contain p-1" alt="" />
                <button className="text-slate-400 hover:text-rose-300" onClick={() => set('logo', null)}><X className="h-4 w-4" /></button></>}
            </div>
            <Field label="Posição da marca d'água">
              <select className="field" value={edit.logo_position} onChange={(e) => set('logo_position', e.target.value)}>
                <option value="top-right">Topo direita</option><option value="top-left">Topo esquerda</option>
                <option value="bottom-right">Base direita</option><option value="bottom-left">Base esquerda</option>
              </select>
            </Field>
            <Range label="Tamanho do logo" value={edit.logo_size ?? 14} min={4} max={40} unit="% da largura" onChange={(v) => set('logo_size', v)} />
            <Range label="Opacidade do logo" value={edit.logo_opacity ?? 0.85} min={0.1} max={1} step={0.05} onChange={(v) => set('logo_opacity', v)} />
            <Range label="Volume padrão" value={edit.lufs ?? -14} min={-24} max={-8} step={0.5} unit=" LUFS" onChange={(v) => set('lufs', v)} />
            <div className="mt-2 flex items-center gap-2">
              <button className="btn btn-primary" onClick={async () => { const b = await brandsApi.save(edit); setEdit(b); reload(); setMsg('Marca salva') }}><Save className="h-4 w-4" />Salvar</button>
              {edit.id && <button className="btn btn-ghost" onClick={async () => { await brandsApi.remove(edit.id!); setEdit(null); reload() }}><Trash2 className="h-4 w-4" />Apagar</button>}
              {msg && <span className="text-xs text-slate-400">{msg}</span>}
            </div>
          </div>
        </Card>
      )}
    </div>
  )
}
