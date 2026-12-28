<script setup lang="ts">
import GuideFrame from './GuideFrame.vue'
</script>

<template>
  <GuideFrame path="/guides/case-chronology">
    <template #answer>A case chronology is a table with one event in each row: date, time, what happened, who says so, and the exact place where they say it. Start it on the first day, add only what a source states, and keep your own conclusions out of it.</template>

    <h2>The five columns you need</h2>
    <div class="scroll" tabindex="0" role="region" aria-label="Example of a chronology">
      <table>
        <thead><tr><th scope="col">Date</th><th scope="col">Time</th><th scope="col">Event</th><th scope="col">Source</th><th scope="col">Page, line</th></tr></thead>
        <tbody>
          <tr><td>14 March 2026</td><td>21:28</td><td>Van leaves the yard</td><td>Gate log</td><td>1, 2</td></tr>
          <tr><td>14 March 2026</td><td>21:30</td><td>Hale says he leaves the harbour</td><td>Hale</td><td>1, 2</td></tr>
          <tr><td>14 March 2026</td><td>about 22:10</td><td>Lee says he sees Hale on Pier 4</td><td>Lee</td><td>1, 4 and 6</td></tr>
        </tbody>
      </table>
    </div>

    <p><a href="/case-chronology-template.csv" download>Download this table as a free template</a>. It opens in Excel, Google Sheets and LibreOffice, and from there you can paste it into Word. It has two more columns: whether the time is certain, and what is still open.</p>

    <h2>Rules that make it hold up</h2>
    <ol class="nums">
      <li><strong>One event, one row.</strong> If two people describe the same event, make two rows. You will want to see that they differ.</li>
      <li><strong>Write “Hale says he leaves”, not “Hale leaves”.</strong> A log entry is a record. A statement is what somebody says.</li>
      <li><strong>Keep “about”.</strong> If the witness said “about ten past ten”, so does the row.</li>
      <li><strong>Never guess morning or evening.</strong> Mark it as open until something settles it.</li>
      <li><strong>Write dates out.</strong> 03/04/2026 is April in London and March in New York.</li>
      <li><strong>Note when clocks disagree.</strong> A camera that runs four minutes fast can create a contradiction that never happened.</li>
    </ol>

    <h2>Spreadsheet, tool or software?</h2>
    <p>For up to about fifty events a spreadsheet is enough. The work is not the sorting, it is reading everything and citing the right line.</p>
    <p>Our <router-link to="/timeline-maker">free timeline maker</router-link> pulls the sentences with times out of text you paste and saves them for Excel. It runs in your browser and sends nothing.</p>
    <p>When a case has scans, photos and hours of video, software that reads those files saves the most time. Whatever you choose, ask one thing: can I click from every row to the line it came from?</p>

    <h2>What to do with it</h2>
    <ul class="dots">
      <li>Look for the hours with no rows. They show what nobody has been asked.</li>
      <li>Look for two rows that cannot both be true. <router-link to="/guides/compare-witness-statements">How to tell a contradiction from a difference</router-link></li>
      <li>Give the other side’s events the same care as your own.</li>
    </ul>
  </GuideFrame>
</template>
