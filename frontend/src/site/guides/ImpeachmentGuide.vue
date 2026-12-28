<script setup lang="ts">
import { BRAND } from '@/brand'
import GuideFrame from './GuideFrame.vue'
</script>

<template>
  <GuideFrame path="/guides/prior-inconsistent-statement">
    <template #answer>Get the witness to repeat today’s version, show when and how the earlier statement was made, then read the earlier words exactly. In United States federal courts the earlier statement can now also prove what it says, even if it was not made under oath. That rule changed on 1 December 2026.</template>

    <h2>What changed on 1 December 2026</h2>
    <p>Federal Rule of Evidence 801(d)(1)(A) used to require that the earlier statement was given under penalty of perjury, for example in a deposition. The amended rule asks only that it <mark>is inconsistent with the declarant’s testimony</mark> and that the witness testifies and can be cross-examined about it.</p>
    <div class="scroll" tabindex="0" role="region" aria-label="The rule before and after the change">
      <table>
        <thead><tr><th scope="col">Earlier statement</th><th scope="col">Until 30 November 2026</th><th scope="col">Since 1 December 2026</th></tr></thead>
        <tbody>
          <tr><td>Deposition or grand jury testimony</td><td>Credibility, and proof of the facts</td><td>Credibility, and proof of the facts</td></tr>
          <tr><td>Interview notes, e-mail, recorded call</td><td>Credibility only</td><td>Credibility, and proof of the facts</td></tr>
        </tbody>
      </table>
    </div>
    <p>Three limits remain. The judge can still keep a statement out under Rule 403. The committee note says the rule is about whether a statement comes in, not whether it is enough to win. And according to Morrison Foerster, cases already pending are covered only as far as that is just and practicable.</p>

    <h2>How to do it, in three steps</h2>
    <p>Trial lawyers often call them commit, credit and confront. The example uses our invented harbour case.</p>
    <ol class="nums">
      <li><strong>Commit.</strong> Have the witness repeat today’s version, in one short question. “You told us you were home by ten?”</li>
      <li><strong>Credit.</strong> Show why the earlier statement deserves weight: the date, who was there, that the witness read and signed it. “You spoke to the officer the next morning, when it was fresh?”</li>
      <li><strong>Confront.</strong> Read the earlier words exactly, with page and line, and stop. Do not ask the witness to explain. The other side will.</li>
    </ol>

    <h2>If the witness denies it</h2>
    <p>You may need to prove the statement another way, with the document or the person who heard it. Since December 2024, Rule 613(b) says the witness must first get the chance to explain or deny it, and the other side the chance to ask about it, unless the court orders otherwise. This does not apply to statements of an opposing party.</p>
    <p>You do not have to show the statement to the witness before you ask, but the other side’s lawyer can ask to see it. And under Rule 607 any party may do this, also the one that called the witness.</p>

    <h2>Find the line before the hearing</h2>
    <ul class="dots">
      <li>Collect everything the witness ever said: interviews, depositions, reports by others, messages, calls.</li>
      <li>Sort it by question, not by date. <router-link to="/guides/compare-witness-statements">How to compare statements</router-link></li>
      <li>Check that both versions really answer the same question. “About ten” and “ten past ten” is not a contradiction.</li>
      <li>Write down page and line of both, and listen to the recording if there is one. A transcript can be wrong.</li>
      <li>Ask who wrote the earlier version. An officer’s summary is not the witness’s own words, and expect an objection.</li>
    </ul>

    <h2>State courts differ</h2>
    <p>All of this is about federal courts. States have their own evidence rules. Some already admitted unsworn statements as proof, others still ask for an oath. Look up the rule of the court you are in.</p>

    <h2>Where {{ BRAND }} fits</h2>
    <p>{{ BRAND }} reads all statements of a case and lists the places where accounts differ, with the words and the page of both. It finds candidates. Whether two lines are truly inconsistent, and whether to use them, is your decision. <router-link to="/demo">See it on the invented harbour case</router-link></p>

    <h2>Sources</h2>
    <ul class="dots">
      <li><a href="https://www.law.cornell.edu/rules/fre/rule_801">Rule 801 with the 2026 committee note</a>, Legal Information Institute, Cornell</li>
      <li><a href="https://www.law.cornell.edu/rules/fre/rule_613">Rule 613</a> and <a href="https://www.law.cornell.edu/rules/fre/rule_607">Rule 607</a>, same source</li>
      <li><a href="https://www.mofo.com/resources/insights/261204-change-to-the-admissibility">Morrison Foerster on the change and on pending cases</a>, 4 December 2026</li>
    </ul>
    <p class="soft">This is general information about United States law, not legal advice. Ask a lawyer about your case.</p>
  </GuideFrame>
</template>
