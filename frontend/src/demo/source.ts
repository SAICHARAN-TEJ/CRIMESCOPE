/** Plays the demo case in the browser. Nothing is sent anywhere. */
import { QUESTION, RESULT, SECTIONS } from './case'
import { DEMO_ID } from './id'
import type { CaseDetail, CaseEvent, CaseSource, WhatIf } from '@/types'


const wait = (ms: number) => new Promise((r) => setTimeout(r, ms))

const ANSWERS: [RegExp, string][] = [
  [/when|time|leave|left/i, 'Marcus Hale says he left at half past nine (statement-hale.docx). Jordan Lee saw him at about ten past ten (statement-lee.pdf, page 1). The log has the van on the pier from 22:04 to 22:26 (harbour-log.txt).'],
  [/van|key|norrell/i, 'The van has the plate KT19 WRE (harbour-log.txt) and belongs to Norrell Marine. Hale says other people have keys (statement-hale.docx). The evidence does not say who.'],
  [/hale|who/i, 'One witness names Marcus Hale (statement-lee.pdf, page 1). The camera shows two people but not their faces (pier-camera.mp4, frame at 00:12). The second person is unknown.'],
]
const PEOPLE: Record<string, string> = {
  hale: 'On record: he was on Pier 4 to return a pump, says he left at half past nine, and says he has never been on board the Meridian.',
  lee: 'On record: works the evening shift at the café, saw a white van and two people with a fuel can, and recognised Marcus Hale.',
  marsh: 'On record: owner of the Meridian, informed by phone at 23:10. The evidence says nothing else.',
}

const SCRIPT: [number, string, Record<string, any>][] = []
const stage = (id: string, ms: number, active: string, done: string) =>
  SCRIPT.push(
    [ms, 'STAGE_UPDATE', { stage: id, state: 'ACTIVE', label: '', detail: active }],
    [0, 'STAGE_UPDATE', { stage: id, state: 'COMPLETED', label: '', detail: done }],
  )
stage('ingest', 400, '4 files received', '4 files received')
stage('triage', 400, 'Sorting files', '3 documents, 1 video')
SCRIPT.push([0, 'STAGE_UPDATE', { stage: 'extract', state: 'ACTIVE', label: '', detail: 'Reading files' }])
RESULT.evidence.forEach((f, i) =>
  SCRIPT.push([500, 'DECOMP_UPDATE', { evidence_id: String(i), filename: f.filename, state: 'done', detail: ['1 page read', '320 characters read', '5 lines read', '1 frame described'][i] }]))
SCRIPT.push([300, 'STAGE_UPDATE', { stage: 'extract', state: 'COMPLETED', label: '', detail: '4 sections of text' }])
stage('understand', 1300, 'Three independent readers are at work', '10 entities, 9 links')
stage('connect', 700, 'Building the case graph', '10 entities, 9 links saved')
stage('challenge', 1200, 'Experts are reviewing the case', '3 expert reviews written')
stage('verify', 900, 'Looking up every quote', '10 of 10 entities matched to an exact quote; 1 contradiction found')
stage('report', 1000, 'Writing the case report', 'Case report written')

export function demoSource(): CaseSource {
  let finished = false
  const created_at = new Date().toISOString()
  const detail = (): CaseDetail => ({
    job_id: DEMO_ID,
    status: finished ? 'completed' : 'processing',
    question: QUESTION,
    files: RESULT.evidence.map((f) => ({ filename: f.filename })),
    result: finished ? RESULT : null,
    error: null,
    conversation: null,
  })
  return {
    list: async () => [{ job_id: DEMO_ID, status: finished ? 'completed' : 'processing', question: QUESTION, files: [], created_at }],
    get: async () => detail(),
    evidence: async () => SECTIONS,
    start: async () => DEMO_ID,
    retry: async () => {},
    remove: async () => {},
    share: async () => {},
    unshare: async () => {},
    download: async () => {},
    people: async () => [
      { persona_id: 'hale', name: 'Marcus Hale', role: '' },
      { persona_id: 'lee', name: 'Jordan Lee', role: '' },
      { persona_id: 'marsh', name: 'Elena Marsh', role: '' },
    ],
    async ask(_id, message, _conversation, person) {
      await wait(700)
      return {
        conversation_id: 'demo',
        message: person ? PEOPLE[person] : ANSWERS.find(([p]) => p.test(message))?.[1]
          ?? 'The demo has prepared answers about Marcus Hale, the van and the times. The real app answers any question from your own evidence.',
      }
    },
    whatIf: async (_id, hypothesis) => hypothesis,
    async whatIfResult(hypothesis): Promise<WhatIf> {
      await wait(1200)
      return {
        status: 'completed',
        hypothesis,
        result: {
          consensus_verdict: 'neutral',
          evaluations: [
            { persona_name: 'Detective Harris', persona_role: 'Homicide Detective', verdict: 'supports', reasoning: 'Other people have keys to the van, and nothing shows who drove it.' },
            { persona_name: 'Counselor Vega', persona_role: 'Legal Advisor', verdict: 'neutral', reasoning: 'The log and the camera record the van, not the driver. This idea can be neither shown nor ruled out.' },
          ],
          new_edges: [{ source: 'Unidentified person', target: 'White van KT19 WRE' }],
          warnings: ['The demo gives this prepared answer to every idea.'],
        },
      }
    },
    watch(_id, onEvent: (e: CaseEvent) => void) {
      let timer = 0
      let i = 0
      const next = () => {
        if (i === SCRIPT.length) {
          finished = true
          onEvent({ event: 'PIPELINE_COMPLETE', data: { status: 'completed' } })
          return
        }
        const [ms, event, data] = SCRIPT[i++]
        timer = window.setTimeout(() => { onEvent({ event, data }); next() }, ms)
      }
      next()
      return () => clearTimeout(timer)
    },
  }
}
