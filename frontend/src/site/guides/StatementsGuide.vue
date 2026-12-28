<script setup lang="ts">
import GuideFrame from './GuideFrame.vue'
</script>

<template>
  <GuideFrame path="/guides/compare-witness-statements">
    <template #answer>Number the lines, turn each statement into single claims, and compare claims that answer the same question. Then sort every difference into one of four kinds, because only one of them is a contradiction.</template>

    <h2>1. Number the lines</h2>
    <p>A finding is only useful if somebody else can check it in a minute. Give each page line numbers and cite “Lee, page 1, line 4”. This costs little and saves the argument later about who said what.</p>

    <h2>2. Break statements into single claims</h2>
    <p>“I left at half past nine and drove straight home” holds two claims: when, and where to. Write them down separately. People are often right about one and wrong about the other.</p>

    <h2>3. Compare by question, not by person</h2>
    <p>Do not read one statement and then the next. Take one question, such as “Where was Hale at ten?”, and collect every line that answers it.</p>
    <div class="scroll" tabindex="0" role="region" aria-label="Example table">
      <table>
        <caption>Where was Marcus Hale at about ten?</caption>
        <thead><tr><th scope="col">Source</th><th scope="col">What it says</th></tr></thead>
        <tbody>
          <tr><td>Hale, page 1, line 2</td><td><mark>At half past nine. I drove straight home.</mark></td></tr>
          <tr><td>Lee, page 1, lines 4 and 6</td><td><mark>About ten past ten.</mark> <mark>One of them was Marcus Hale.</mark></td></tr>
          <tr><td>Gate log, line 3</td><td><mark>22:04 van in</mark></td></tr>
        </tbody>
      </table>
    </div>

    <h2>4. Sort the differences</h2>
    <ul class="dots">
      <li><strong>A contradiction:</strong> both cannot be true. Hale at home at 22:10, and Hale on the pier at 22:10.</li>
      <li><strong>A gap:</strong> one person mentions something the other leaves out. Leaving out is not denying. Ask.</li>
      <li><strong>Two different things:</strong> “bus 4417” and “the number 12 bus” can be the same bus. One is its number, the other its route.</li>
      <li><strong>An estimate:</strong> “about ten” and “ten past ten” agree well enough. Note who looked at a clock and who guessed.</li>
    </ul>

    <h2>5. Write the question, not the verdict</h2>
    <p>A difference does not tell you who is wrong. Both may be honest. Turn it into a question for the next interview: “You said you did not go back. How sure are you of the time you left?”</p>
    <p>Look for something that does not depend on memory: a log, a receipt, a camera, a phone record. Check its clock first.</p>

    <p>If the case goes to trial, read <router-link to="/guides/prior-inconsistent-statement">how to impeach a witness with an earlier statement</router-link>.</p>

    <h2>Common mistakes</h2>
    <ul class="dots">
      <li>Joining people or number plates that look alike. KTW 191 is not KTW 192.</li>
      <li>Treating a transcript as the recording. Listen to the passage that matters.</li>
      <li>Quoting from a summary. Always go back to the page.</li>
      <li>Stopping at the first contradiction. The gap next to it may explain it.</li>
    </ul>
    <p><router-link to="/timeline-maker">Put the times in order for free</router-link>, or see how software does steps 1 to 4 in <router-link to="/demo">the demo case</router-link>.</p>
  </GuideFrame>
</template>
