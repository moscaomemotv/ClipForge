// "Salvos neste aparelho": guarda os videos gerados no IndexedDB do navegador (nao sai do aparelho).
export type SavedClip = { id: string; title: string; text: string; created: number; duration: number; blob: Blob; srt?: string }

function db(): Promise<IDBDatabase> {
  return new Promise((res, rej) => {
    const r = indexedDB.open('clipforge-device', 1)
    r.onupgradeneeded = () => r.result.createObjectStore('clips', { keyPath: 'id' })
    r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error)
  })
}
async function tx<T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const d = await db()
  return new Promise((res, rej) => { const r = fn(d.transaction('clips', mode).objectStore('clips')); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error) })
}
export const listSaved = async () => ((await tx('readonly', (s) => s.getAll())) as SavedClip[]).sort((a, b) => b.created - a.created)
export const putSaved = (c: SavedClip) => tx('readwrite', (s) => s.put(c))
export const deleteSaved = (id: string) => tx('readwrite', (s) => s.delete(id))
