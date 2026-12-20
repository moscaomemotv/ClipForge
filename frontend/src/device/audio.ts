/** Le o audio do video, em 16 kHz mono (o que o Whisper espera), e a energia por meio segundo. */
export async function decodeAudio(file: Blob): Promise<{ pcm: Float32Array; energy: number[]; hop: number }> {
  const ctx = new (window.AudioContext || (window as any).webkitAudioContext)({ sampleRate: 16000 })
  try {
    const buf = await ctx.decodeAudioData(await file.arrayBuffer())
    let pcm: Float32Array
    if (buf.sampleRate === 16000 && buf.numberOfChannels === 1) pcm = buf.getChannelData(0)
    else {
      // Safari antigo ignora sampleRate no AudioContext: reamostra com OfflineAudioContext
      const off = new OfflineAudioContext(1, Math.ceil(buf.duration * 16000), 16000)
      const src = off.createBufferSource(); src.buffer = buf; src.connect(off.destination); src.start()
      pcm = (await off.startRendering()).getChannelData(0)
    }
    return { pcm, ...energyOf(pcm, 16000) }
  } finally {
    ctx.close().catch(() => {})
  }
}

function energyOf(pcm: Float32Array, sr: number, hop = 0.5) {
  const n = Math.floor(sr * hop)
  const frames = Math.max(1, Math.floor(pcm.length / n))
  const rms: number[] = []
  for (let f = 0; f < frames; f++) {
    let s = 0
    for (let i = f * n; i < (f + 1) * n && i < pcm.length; i++) s += pcm[i] * pcm[i]
    rms.push(Math.sqrt(s / n + 1e-9))
  }
  const sorted = [...rms].sort((a, b) => a - b)
  const med = sorted[Math.floor(sorted.length / 2)] || 1
  return { energy: rms.map((r) => r / (med + 1e-9)), hop }
}
