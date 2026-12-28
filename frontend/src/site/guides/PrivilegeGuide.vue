<script setup lang="ts">
import { BRAND } from '@/brand'
import GuideFrame from './GuideFrame.vue'
</script>

<template>
  <GuideFrame path="/guides/ai-attorney-client-privilege">
    <template #answer>It can, and courts do not agree yet. In February 2026 a federal judge in New York ruled that a defendant’s chats with a public AI tool were protected neither by attorney-client privilege nor as work product. Two other federal courts protected the AI work of people who represented themselves.</template>

    <h2>What United States v. Heppner decided</h2>
    <p>The case is <em>United States v. Heppner</em>, 25 Cr. 503 (JSR), Southern District of New York, memorandum of 17 February 2026. Judge Rakoff called it a question of first impression nationwide.</p>
    <p>The defendant had used Claude, a public AI tool made by Anthropic, on his own to think through his defence, and later gave the results to his lawyers. The court gave three reasons:</p>
    <ol class="nums">
      <li><strong>No lawyer.</strong> An AI platform is not an attorney, so there was no attorney-client relationship.</li>
      <li><strong>No confidentiality.</strong> The privacy policy he had accepted allowed the provider to collect what he typed and what came back, to train on it, and to disclose it to third parties.</li>
      <li><strong>No request for legal advice.</strong> He used the tool of his own accord, not because his lawyers told him to. The judge called this the closer call.</li>
    </ol>

    <p>For the same reason the papers were not work product: they were not prepared at the request of counsel.</p>

    <h2>What the court left open</h2>
    <p>The memorandum says that <mark>had counsel directed Heppner to use Claude</mark>, it might arguably have worked like a trained professional who acts as the lawyer’s agent. It did not decide that. It also did not rule on tools that keep everything inside a firm.</p>
    <p>It is one decision by one trial court.</p>

    <h2>Two courts that saw it differently</h2>
    <ul class="dots">
      <li><strong><em>Warner v. Gilbarco</em>, Eastern District of Michigan, 10 February 2026.</strong> A woman without a lawyer had used ChatGPT in her own case. The court protected that work and called such programs “tools, not persons”, so using one did not give the protection away.</li>
      <li><strong><em>Morgan v. V2X</em>, District of Colorado, 30 March 2026.</strong> Work product also covers people who represent themselves. But the tool itself had to be named, and confidential material may go only into AI whose provider is bound by contract not to train on it or pass it on.</li>
    </ul>
    <p>Both were civil cases about work product, and neither person had a lawyer. What happens when somebody with a lawyer uses AI alone in a civil case is still open.</p>

    <h2>What the American Bar Association says</h2>
    <p>Formal Opinion 512 of 29 July 2024 applies the duty of confidentiality to generative AI. Summaries of it agree on the main point: before a lawyer puts client information into a tool that learns from its input, the client must give informed consent, and a general sentence in the engagement letter is not enough for that.</p>

    <h2>Questions to ask before you use any AI on a case</h2>
    <ul class="dots">
      <li>Where does the text go, and who can read it there?</li>
      <li>Does the provider keep it, train on it, or reserve the right to pass it on? Read the terms, not the advertisement.</li>
      <li>Who asked for this work? If it is for a legal matter, let the lawyer direct it, in writing.</li>
      <li>Does the client know, and did they agree?</li>
      <li>Could the same work be done on a computer you control?</li>
    </ul>

    <h2>Where {{ BRAND }} fits, and where it does not</h2>
    <p>{{ BRAND }} can run with an AI model on your own server, so that nobody outside receives the text. That answers the first two questions. It does not make a document privileged: who did the work, for whom and why still decides that.</p>
    <p>If you connect it to a cloud AI service instead, all the questions above apply to that service.</p>

    <h2>Sources</h2>
    <ul class="dots">
      <li><a href="https://www.akingump.com/a/web/ssTGsd5NHbtZ1onzXQMTye/1_25-cr-503-27-memorandum.pdf">The memorandum in United States v. Heppner (PDF, 12 pages)</a>, published by Akin Gump</li>
      <li><a href="https://www.venable.com/insights/publications/2026/02/ai-privilege-and-the-heppner-ruling-what-the-court">Venable on what the ruling does and does not hold</a></li>
      <li><a href="https://www.mintz.com/insights-center/viewpoints/54731/2026-04-29-three-courts-no-consensus-evolving-privilege-landscape">Mintz compares Heppner, Warner and Morgan</a>, 29 April 2026</li>
      <li><a href="https://www.paulweiss.com/insights/client-memos/federal-courts-reach-different-outcomes-on-whether-ai-generated-materials-warrant-work-product-protection">Paul, Weiss on why Heppner and Warner differ</a></li>
      <li><a href="https://www.lawfaremedia.org/article/ai-and-privilege-after-united-states-v.-heppner">A critical view in Lawfare</a></li>
      <li><a href="https://www.2civility.org/breaking-down-the-abas-guidance-on-using-generative-ai-in-legal-practice/">ABA Formal Opinion 512, explained</a> by 2Civility, the Illinois Supreme Court Commission on Professionalism</li>
    </ul>
    <p class="soft">This is general information about United States law, not legal advice. Ask a lawyer about your case.</p>
  </GuideFrame>
</template>
