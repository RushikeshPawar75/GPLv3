<script setup>
import { onMounted, ref } from 'vue'
import { api } from './store'
import { size } from './format'

const data = ref(null)
const asking = ref('')
const busy = ref(false)
const error = ref('')
const note = ref('')

onMounted(async () => (data.value = await api('fixes').catch(() => null)))

async function act(path, done) {
  busy.value = true
  error.value = note.value = ''
  try {
    const result = await api(path, {}, 'POST')
    note.value = done(result)
    data.value = path === 'fixes/mariadb' ? await api('fixes') : result
  } catch (e) {
    error.value = e.message
  }
  asking.value = ''
  busy.value = false
}
const day = (t) => new Date(t * 1000).toLocaleString()
const rows = [['Memory in use', 'memory_used'], ['Swap in use', 'swap_used'], ['MariaDB memory', 'mariadb']]
</script>

<template>
  <template v-if="data">
    <h2>One-time fixes</h2>
    <p v-if="error" class="bad" role="alert">⚠ {{ error }}</p>
    <p v-if="note" class="finding good" role="status">✓ {{ note }}</p>
    <div class="two">
      <div class="panel">
        <strong>More swap</strong>
        <template v-if="data.add_swap_gb && !data.has_extra">
          <p class="muted">Adds {{ data.add_swap_gb }} GB, making {{ data.target_gb }} GB. It stops freezes when memory runs out, but is
            much slower than memory. Uses {{ data.add_swap_gb }} GB of disk ({{ size(data.disk_free) }} free).</p>
          <button v-if="asking !== 'swap'" class="secondary" @click="asking = 'swap'">Add swap…</button>
          <button v-else class="primary" :disabled="busy" @click="act('fixes/swap', () => 'Swap added.')">
            {{ busy ? 'Adding…' : 'Yes, add it (asks for your password)' }}</button>
        </template>
        <p v-else class="muted">✓ Swap is {{ size(data.now.swap_total) }}. Nothing to do.</p>
      </div>
      <div class="panel">
        <strong>Restart MariaDB</strong>
        <p class="muted">Frees memory it has built up ({{ size(data.now.mariadb) }} now). Every site is unavailable for a few seconds.</p>
        <button v-if="asking !== 'db'" class="secondary" @click="asking = 'db'">Restart…</button>
        <button v-else class="primary" :disabled="busy"
          @click="act('fixes/mariadb', (r) => `MariaDB restarted: ${size(r.before)} before, ${size(r.after)} now.`)">
          {{ busy ? 'Restarting…' : 'Yes, restart it (asks for your password)' }}</button>
      </div>
    </div>

    <h2>Before and after</h2>
    <div class="tablewrap">
      <table>
        <thead><tr><th></th><th class="num">{{ data.baseline ? `Then (${day(data.baseline.when)})` : 'Then' }}</th><th class="num">Now</th></tr></thead>
        <tbody><tr v-for="[label, key] in rows" :key="key">
          <th scope="row">{{ label }}</th><td class="num">{{ data.baseline ? size(data.baseline[key]) : '—' }}</td>
          <td class="num">{{ size(data.now[key]) }}</td></tr></tbody>
      </table>
    </div>
    <button class="secondary" :disabled="busy" @click="act('fixes/remember', () => 'Saved these figures to compare with later.')">
      Remember today's figures</button>
  </template>
</template>
