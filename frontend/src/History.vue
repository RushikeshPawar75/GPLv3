<script setup>
import { defineAsyncComponent, onMounted, ref } from 'vue'
import { api } from './store'
import PageHeader from './PageHeader.vue'
const Terminal = defineAsyncComponent(() => import('./Terminal.vue'))

const entries = ref(null)
const open = ref(null)
const error = ref('')
const words = { done: '✓ Finished', failed: '✕ Failed', cancelled: '○ Cancelled' }

async function show(id) {
  error.value = ''
  try {
    open.value = await api(`history/${id}`)
  } catch (e) {
    error.value = e.message
  }
}
onMounted(async () => {
  try {
    entries.value = await api('history')
  } catch (e) {
    error.value = e.message
  }
})
</script>

<template>
  <PageHeader icon="History" title="History" text="Logs of past installations. Passwords are removed before they are saved." />
  <p v-if="error" class="bad" role="alert">⚠ {{ error }}</p>
  <p v-if="entries && !entries.length" class="panel empty">Nothing yet. The log of your next installation will appear here.</p>
  <table v-else-if="entries">
    <thead><tr><th>When</th><th>What</th><th>Result</th><th class="num">Took</th><th><span class="sr">Open</span></th></tr></thead>
    <tbody>
      <tr v-for="e in entries" :key="e.id">
        <td>{{ new Date(e.when * 1000).toLocaleString() }}</td><td>{{ e.title }}</td>
        <td :class="{ bad: e.status === 'failed' }">{{ words[e.status] }}</td>
        <td class="num">{{ Math.floor(e.elapsed / 60) }}:{{ String(e.elapsed % 60).padStart(2, '0') }}</td>
        <td class="num"><button class="secondary" :aria-pressed="open?.id === e.id" @click="show(e.id)">Open log</button></td>
      </tr>
    </tbody>
  </table>
  <template v-if="open">
    <h2>{{ open.title }}</h2>
    <Terminal :key="open.id" :lines="open.logs" :id="open.id" />
  </template>
</template>
