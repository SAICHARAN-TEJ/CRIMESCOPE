/**
 * Live progress of one case. After a dropped connection it continues behind the last
 * event it received, so nothing is missed or shown twice.
 */
import { wsOrigin } from '@/config'
import type { CaseEvent } from '@/types'

const REFUSED: Record<number, string> = {
  4404: 'This case does not exist any more.',
  4029: 'This case is open in too many windows. Close some and reload.',
}
const MAX_WAIT_MS = 15_000

export function watchCase(
  id: string,
  token: () => string,
  resume: () => Promise<boolean>,
  onEvent: (e: CaseEvent) => void,
  onProblem: (message: string) => void,
): () => void {
  let socket: WebSocket | null = null
  let timer = 0
  let after = '0'
  let failures = 0
  let done = false

  function open() {
    socket = new WebSocket(`${wsOrigin()}/ws/analysis/${encodeURIComponent(id)}`)
    // The token goes in the first message, never in the address, which gets logged.
    socket.onopen = () => socket?.send(JSON.stringify({ type: 'auth', token: token(), after }))
    socket.onmessage = (m) => {
      const message = JSON.parse(m.data)
      if (failures) onProblem('')
      failures = 0
      if (message.id) after = message.id
      const events: CaseEvent[] = message.event === 'BATCH_UPDATE' ? message.data.events : [message]
      for (const e of events) {
        if (e?.event === 'PIPELINE_COMPLETE') done = true
        if (e?.event) onEvent({ event: e.event, data: e.data ?? {} })
      }
    }
    socket.onclose = async (e) => {
      if (done) return
      if (REFUSED[e.code]) {
        done = true
        onProblem(REFUSED[e.code])
        return
      }
      if (e.code === 4401) await resume()
      failures++
      if (failures > 2) onProblem('Live progress is interrupted. Trying to reconnect.')
      if (!done) timer = window.setTimeout(open, Math.min(500 * 2 ** failures, MAX_WAIT_MS))
    }
  }

  open()
  return () => {
    done = true
    clearTimeout(timer)
    socket?.close()
  }
}
