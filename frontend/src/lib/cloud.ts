import { createClient, type Session, type SupabaseClient } from '@supabase/supabase-js'
import { useEffect, useState } from 'react'

// Projeto Supabase "ClipForge". A chave publishable e publica por design (o acesso e protegido por RLS);
// para usar outro projeto, defina VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY (ou "off" para desligar).
const url = import.meta.env.VITE_SUPABASE_URL || 'https://bttoirfzknegonvzxxtg.supabase.co'
const key = import.meta.env.VITE_SUPABASE_ANON_KEY || 'sb_publishable_IdRCTjUKER5YYltyOYQH7A_n_OPqnb9'
const off = url === 'off' || key === 'off'

/** Supabase e opcional: sem as variaveis, o app funciona 100% local. */
export const supabase: SupabaseClient | null = url && key && !off ? createClient(url, key) : null
export const cloudEnabled = !!supabase

export type Render = {
  id: string; module: 'clips' | 'captions' | 'autoedit'; title: string; source_name: string | null
  duration: number | null; score: number | null; local_url: string | null; storage_path: string | null
  details: Record<string, any>; created_at: string
}

export function useSession() {
  const [session, setSession] = useState<Session | null>(null)
  useEffect(() => {
    if (!supabase) return
    supabase.auth.getSession().then(({ data }) => setSession(data.session))
    const { data } = supabase.auth.onAuthStateChange((_e, s) => setSession(s))
    return () => data.subscription.unsubscribe()
  }, [])
  return session
}

export async function signIn(email: string) {
  if (!supabase) throw new Error('Supabase nao configurado')
  const { error } = await supabase.auth.signInWithOtp({ email, options: { emailRedirectTo: location.origin } })
  if (error) throw error
}

export async function signOut() {
  await supabase?.auth.signOut()
}

/** Registra um render no historico (silencioso se nao estiver logado). */
export async function saveRender(r: Omit<Render, 'id' | 'created_at' | 'storage_path' | 'details'> & { details?: any }) {
  if (!supabase) return
  const { data } = await supabase.auth.getSession()
  if (!data.session) return
  await supabase.from('renders').insert({ ...r, details: r.details ?? {} })
}

export async function listRenders(): Promise<Render[]> {
  if (!supabase) return []
  const { data, error } = await supabase.from('renders').select('*').order('created_at', { ascending: false }).limit(200)
  if (error) throw error
  return data as Render[]
}

export async function deleteRender(r: Render) {
  if (!supabase) return
  if (r.storage_path) await supabase.storage.from('renders').remove([r.storage_path])
  const { error } = await supabase.from('renders').delete().eq('id', r.id)
  if (error) throw error
}

/** Baixa o video do motor local e envia para o bucket privado "renders". */
export async function uploadRender(r: Render): Promise<string> {
  if (!supabase || !r.local_url) throw new Error('Nada para enviar')
  const { data: s } = await supabase.auth.getSession()
  if (!s.session) throw new Error('Entre na sua conta primeiro')
  const res = await fetch(r.local_url)
  if (!res.ok) throw new Error('O arquivo nao esta mais no seu PC (ou o motor local esta fechado).')
  const blob = await res.blob()
  const path = `${s.session.user.id}/${r.id}.mp4`
  const { error } = await supabase.storage.from('renders').upload(path, blob, { contentType: 'video/mp4', upsert: true })
  if (error) throw new Error(error.message.includes('size') ? 'Arquivo grande demais para o plano do Supabase.' : error.message)
  const { error: e2 } = await supabase.from('renders').update({ storage_path: path }).eq('id', r.id)
  if (e2) throw e2
  return path
}

export async function signedUrl(path: string): Promise<string> {
  if (!supabase) throw new Error('Supabase nao configurado')
  const { data, error } = await supabase.storage.from('renders').createSignedUrl(path, 60 * 60 * 24 * 7)
  if (error) throw error
  return data.signedUrl
}
