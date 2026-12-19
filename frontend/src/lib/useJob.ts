import { useEffect, useRef, useState } from 'react'
import { api, type Job } from './api'
import { notifyJob } from './notify'

/** Acompanha um job ate terminar (polling a cada 800 ms). */
export function useJob(onDone?: (job: Job) => void) {
  const [job, setJob] = useState<Job | null>(null)
  const doneRef = useRef(onDone)
  doneRef.current = onDone

  useEffect(() => {
    if (!job || !['queued', 'running'].includes(job.status)) return
    const t = setTimeout(async () => {
      try {
        const j = await api.job(job.id)
        setJob(j)
        if (j.status === 'done') doneRef.current?.(j)
        if (j.status !== job.status) notifyJob(j)
      } catch { /* backend reiniciando */ }
    }, 800)
    return () => clearTimeout(t)
  }, [job])

  const running = !!job && ['queued', 'running'].includes(job.status)
  return { job, setJob, running }
}
