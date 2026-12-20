import { api, type User } from './api'

// Historico na nuvem (Supabase). Tudo passa pelo motor local: o navegador nao guarda nenhum token
// do Supabase (nem no localStorage). O motor usa a sessao do login (cookie httpOnly) e o RLS do
// banco garante que cada usuario so enxerga os proprios dados.

let current: { enabled: boolean; user: User | null } = { enabled: false, user: null }
export function setCloudUser(enabled: boolean, user: User | null) { current = { enabled, user } }
export const cloudReady = () => current.enabled && !!current.user

export type Render = {
  id: string; module: 'clips' | 'captions' | 'autoedit' | 'youtube' | 'social'; title: string; source_name: string | null
  duration: number | null; score: number | null; local_url: string | null; storage_path: string | null
  details: Record<string, any>; created_at: string
}

/** Registra um render no historico (silencioso se o login estiver desligado ou sem conta). */
export async function saveRender(r: Omit<Render, 'id' | 'created_at' | 'storage_path' | 'details'> & { details?: any }) {
  if (!cloudReady()) return
  await api.cloudAdd({ ...r, details: r.details ?? {} })
}

export const listRenders = (): Promise<Render[]> => api.cloudList()
export const deleteRender = (r: Render) => api.cloudDelete(r.id)
export const uploadRender = (r: Render) => api.cloudUpload(r.id).then((x) => x.storage_path)
export const signedUrl = (r: Render) => api.cloudLink(r.id).then((x) => x.url)
