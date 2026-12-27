/** The demo case. All people, places and events are invented. */
import type { CaseResult, Entity, Relationship, Section, Verification } from '@/types'

export const QUESTION = 'Who took the Meridian from Pier 4?'

export const SECTIONS: Section[] = [
  {
    source: 'statement-lee.pdf, page 1',
    text: `Statement of Jordan Lee

I work the evening shift at the café on Pier 4. At about ten past ten I was taking the bins out when I saw a white van parked by the gate. The side door was open.

Two people were carrying a fuel can towards the berth where the Meridian was tied up. One of them was Marcus Hale. I know him because he repaired our freezer in May. I did not recognise the other person.

A few minutes later I heard an engine start, and the Meridian left without lights.`,
  },
  {
    source: 'statement-hale.docx',
    text: `Statement of Marcus Hale

I was on Pier 4 that evening to return a pump I had borrowed. I left at half past nine and drove straight home. I did not see anyone near the Meridian.

The van is registered to my employer, Norrell Marine, and other people have keys. I have never been on board the Meridian.`,
  },
  {
    source: 'harbour-log.txt',
    text: `HARBOUR LOG, PIER 4

21:40  Gate camera offline for maintenance until 21:55.
22:04  White van, plate KT19 WRE, enters by the east gate.
22:21  Meridian leaves berth 7. No departure was booked.
22:26  White van, plate KT19 WRE, leaves by the east gate.
23:10  Owner of the Meridian, Elena Marsh, informed by phone.`,
  },
  {
    source: 'pier-camera.mp4, frame at 00:12',
    text: `Scene: A pier at night, lit by one lamp. A white van stands beside an open gate.
People: Two people walk away from the van. One wears a dark jacket, the other a light cap. Their faces are not visible.
Objects: They carry a red fuel can between them.
Visible text: "NORRELL MARINE" on the side of the van.`,
  },
]

const e = (id: string, type: string, name: string, quote: string, source: number, role = '', votes = 3): Entity => ({
  id, type, name, quote, source: SECTIONS[source].source, confidence: votes / 3, votes: `${votes} of 3`,
  verification: 'quoted', properties: role ? { role } : {},
})
const r = (source_id: string, target_id: string, type: string, quote: string, source: number, verification: Verification = 'quoted'): Relationship => ({
  source_id, target_id, type, quote, source: SECTIONS[source].source, confidence: 1, verification,
})

export const RESULT: CaseResult = {
  evidence: [
    { filename: 'statement-lee.pdf', kind: 'pdf', sha256: '5e0c1b7f94d2a8630f7be91c24a6d35870b9ce12f4836ad5710c8e2b963fd047' },
    { filename: 'statement-hale.docx', kind: 'docx', sha256: 'a4179c03e8d65b2f91c07ae4583d6b1fe29470d8c53ab61f0e927d84b5c3160a' },
    { filename: 'harbour-log.txt', kind: 'text', sha256: '1f86d20ba7c94e35d06182fb79ae5cd340e7951b8c2da46f73b09e15c8d6a427' },
    { filename: 'pier-camera.mp4', kind: 'video', sha256: 'c93b5ae701f4d82696be03c7185da9f24e60b7d31fa85c9207e4d61b38f7a05e' },
  ],
  entities: [
    e('hale', 'Person', 'Marcus Hale', 'One of them was Marcus Hale.', 0, 'under suspicion'),
    e('lee', 'Person', 'Jordan Lee', 'Statement of Jordan Lee', 0, 'witness'),
    e('second', 'Person', 'Unidentified person', 'I did not recognise the other person.', 0, 'not identified', 2),
    e('marsh', 'Person', 'Elena Marsh', 'Owner of the Meridian, Elena Marsh', 2, 'owner'),
    e('meridian', 'Vehicle', 'Meridian', 'Meridian leaves berth 7.', 2),
    e('van', 'Vehicle', 'White van KT19 WRE', 'White van, plate KT19 WRE, enters by the east gate.', 2),
    e('norrell', 'Organization', 'Norrell Marine', 'The van is registered to my employer, Norrell Marine', 1),
    e('pier', 'Location', 'Pier 4', 'I work the evening shift at the café on Pier 4.', 0),
    e('departure', 'Event', 'Departure of the Meridian', 'the Meridian left without lights', 0),
    e('can', 'Evidence', 'Fuel can', 'They carry a red fuel can between them.', 3),
  ],
  relationships: [
    r('lee', 'hale', 'WITNESSED', 'One of them was Marcus Hale.', 0),
    r('hale', 'norrell', 'WORKS_FOR', 'The van is registered to my employer, Norrell Marine', 1),
    r('norrell', 'van', 'OWNS', 'The van is registered to my employer, Norrell Marine', 1),
    r('van', 'pier', 'LOCATED_AT', 'White van, plate KT19 WRE, enters by the east gate.', 2),
    r('hale', 'can', 'CARRIED', 'Two people were carrying a fuel can', 0),
    r('second', 'can', 'CARRIED', 'Two people were carrying a fuel can', 0),
    r('marsh', 'meridian', 'OWNS', 'Owner of the Meridian, Elena Marsh', 2),
    r('meridian', 'departure', 'INVOLVED_WITH', 'Meridian leaves berth 7. No departure was booked.', 2),
    r('departure', 'pier', 'OCCURRED_AT', 'Meridian leaves berth 7.', 2),
  ],
  perspectives: [
    {
      persona_name: 'Detective Harris', persona_role: 'Homicide Detective',
      insight: 'The van arrives 17 minutes before the boat leaves and drives away 5 minutes after. Someone therefore drove the van away while the boat was already at sea, so at least two people were involved.\n\nOnly one witness places Hale there. That is a strong lead, not proof.',
      suspicions: ['Hale’s account ends before the van enters the log', 'Nobody has asked who else at Norrell Marine had keys that night'],
      alternative_interpretations: ['A colleague with a key used the van'],
      follow_up_questions: ['Where was Hale’s phone between 21:30 and 22:30?'],
    },
    {
      persona_name: 'Dr. Park', persona_role: 'Witness Psychologist',
      insight: 'Jordan Lee knew Marcus Hale before that night, which makes the recognition more reliable than naming a stranger. It was dark, however, and Lee does not say how far away the two people were.',
      suspicions: ['Distance and lighting are not recorded'], alternative_interpretations: [],
      follow_up_questions: ['How long did you see his face, and from where?'],
    },
    {
      persona_name: 'Counselor Vega', persona_role: 'Legal Advisor',
      insight: 'The camera supports the van and the fuel can, but not the identity of either person. A defence would point out that the gate camera was offline until 21:55, the period in which Hale says he left.',
      suspicions: ['The camera gap covers the time Hale says he left'], alternative_interpretations: [],
      follow_up_questions: ['Is there a second camera on the road to the pier?'],
    },
  ],
  contradictions: [
    {
      topic: 'When Marcus Hale left the pier',
      explanation: 'Hale says he had gone by 21:30. Jordan Lee saw him by the van about 40 minutes later.',
      first: { quote: 'I left at half past nine and drove straight home.', source: 'statement-hale.docx' },
      second: { quote: 'At about ten past ten I was taking the bins out when I saw a white van parked by the gate.', source: 'statement-lee.pdf, page 1' },
    },
  ],
  report: {
    question: QUESTION,
    summary: 'The evidence points to two people who came in a Norrell Marine van. One was named by a witness as Marcus Hale. The other has not been identified.\n\nHale denies being there at the time. The harbour log and the camera confirm the van, but neither shows who was in it. His presence rests on one witness.',
    key_findings: [
      { finding: 'A witness who already knew Marcus Hale saw him carrying fuel to the boat.', quote: 'One of them was Marcus Hale. I know him because he repaired our freezer in May.', source: 'statement-lee.pdf, page 1', verified: true },
      { finding: 'The van was on the pier when the boat left.', quote: 'White van, plate KT19 WRE, enters by the east gate.', source: 'harbour-log.txt', verified: true },
      { finding: 'The camera shows two people with a fuel can, but not their faces.', quote: 'Their faces are not visible.', source: 'pier-camera.mp4, frame at 00:12', verified: true },
      { finding: 'The boat left without permission.', quote: 'No departure was booked.', source: 'harbour-log.txt', verified: true },
    ],
    timeline: [
      { time: '21:30', event: 'Marcus Hale leaves the pier, by his own account', source: 'statement-hale.docx' },
      { time: '21:40', event: 'The gate camera goes offline for 15 minutes', source: 'harbour-log.txt' },
      { time: '22:04', event: 'The white van enters by the east gate', source: 'harbour-log.txt' },
      { time: 'About 22:10', event: 'Jordan Lee sees two people carry a fuel can to the berth', source: 'statement-lee.pdf, page 1' },
      { time: '22:21', event: 'The Meridian leaves without lights', source: 'harbour-log.txt' },
      { time: '22:26', event: 'The van drives away', source: 'harbour-log.txt' },
    ],
    evidence_gaps: ['Who the second person was', 'Who drove the van away after the boat had left', 'Where the Meridian is now'],
    recommended_actions: ['Ask Norrell Marine who had keys to the van that evening', 'Look for other cameras on the road to the pier', 'Ask Jordan Lee how far away the two people were'],
  },
  warnings: [],
  stages: [],
}
