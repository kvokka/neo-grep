<script setup>
import { ref } from 'vue'
import DefaultTheme from 'vitepress/theme'

const status = ref('')

async function copy(event) {
  const button = event.target.closest('button.copy')
  if (!button) return
  // VitePress reports success even when its fallback copy command returns false.
  event.stopPropagation()
  button.focus({ preventScroll: true })
  const code = button.parentElement.querySelector('pre code')
  status.value = ''
  let message
  try {
    await navigator.clipboard.writeText(code.textContent.trimEnd())
    message = 'Copied'
  } catch {
    message = 'Select the text and copy it manually.'
  }
  if (document.activeElement === button) status.value = message
}
</script>

<template>
  <DefaultTheme.Layout @click="copy" @focusout="status = ''">
    <template #layout-bottom>
      <div role="status" class="copy-status">{{ status }}</div>
    </template>
  </DefaultTheme.Layout>
</template>

<style scoped>
.copy-status:not(:empty) {
  position: fixed;
  z-index: 40;
  inset: auto 1rem 1rem;
  margin: auto;
  width: fit-content;
  padding: .5rem 1rem;
  border-radius: .5rem;
  background: var(--vp-c-text-1);
  color: var(--vp-c-bg);
  pointer-events: none;
}
</style>
