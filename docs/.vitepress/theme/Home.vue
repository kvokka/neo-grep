<script setup>
import { ref } from 'vue'
import { withBase } from 'vitepress'
import tutorial from '../../first-search.md?raw'
import install from '../../install.md?raw'

const block = (page, lang) => [...page.matchAll(/^```(\w+)\n([\s\S]*?)\n```/gm)]
  .filter(match => match[1] === lang).map(match => match[2])
const [sample, ...queries] = block(tutorial, 'sh')
const source = sample.split('\n').slice(1, -1).join('\n')
const results = block(tutorial, 'text')
const build = block(install, 'sh')[0]
const mode = ref(1)
const status = ref('Copy')
async function copy() {
  try {
    await navigator.clipboard.writeText(build)
    status.value = 'Copied'
  } catch {
    status.value = 'Select the commands and copy them'
  }
}
</script>

<template>
  <main class="front">
    <section class="lead">
      <div>
        <h1>Search code <br><span>by text, syntax <br>or meaning.</span></h1>
        <p>Run <code>ng</code> in your terminal or connect a coding agent. All three searches run locally in one binary.</p>
        <div class="actions">
          <a :href="withBase('/first-search.html')">First search</a>
          <a :href="withBase('/queries.html')">Choose a search</a>
        </div>
      </div>
      <div class="demo">
        <header>shop.rs <span>Rust</span></header>
        <pre><code>{{ source }}</code></pre>
        <div class="modes" role="group" aria-label="Search mode">
          <button v-for="(name, i) in ['Text', 'Syntax', 'Meaning']" :key="name"
            :aria-pressed="mode === i" @click="mode = i">{{ name }}</button>
        </div>
        <div aria-live="polite">
          <pre class="query"><code>{{ queries[mode] }}</code></pre>
          <pre class="output"><code>{{ results[mode] }}</code></pre>
        </div>
      </div>
    </section>
    <section class="film">
      <div>
        <h2>Which line charges the order?</h2>
        <p>Watch the three searches or <a :href="withBase('/first-search.html')">read the example</a> step by step.</p>
      </div>
      <slot />
    </section>
    <section class="setup">
      <div>
        <h2>Build from source</h2>
        <p>Start with <a :href="withBase('/install.html')">the prerequisites</a> and an empty directory.</p>
      </div>
      <div class="snippet">
        <button @click="copy" aria-live="polite">{{ status }}</button>
        <pre><code>{{ build }}</code></pre>
      </div>
    </section>
    <section class="destinations">
      <a :href="withBase('/agents.html')"><h2>Connect an agent</h2><p>Give an MCP client three search tools over standard input and output.</p></a>
      <a :href="withBase('/indexes.html')"><h2>Control the index</h2><p>Choose where to keep file data and when to build the cache.</p></a>
      <a :href="withBase('/troubleshooting.html')"><h2>Find missing results</h2><p>Check file selection, patterns and exit codes.</p></a>
    </section>
  </main>
</template>
