<script setup>
import { computed, ref } from 'vue'
import { inventory } from './inventory'
import { removal } from './store'
import { size } from './format'
import DropSite from './DropSite.vue'
import Icon from './Icon.vue'

const props = defineProps({ live: Object })
const search = ref('')
const order = ref('bench')
const dropping = ref(null)
const sites = computed(() => (inventory.data?.benches || []).flatMap((b) => b.sites.map((s) => ({ ...s, bench: b }))))
const shown = computed(() => {
  const text = search.value.trim().toLowerCase()
  const found = sites.value.filter((s) => `${s.name} ${s.bench.name} ${s.database}`.toLowerCase().includes(text))
  return order.value === 'size' ? [...found].sort((a, b) => b.size - a.size) : found
})
const total = computed(() => sites.value.reduce((sum, s) => sum + s.size, 0))
const largest = computed(() => Math.max(1, ...sites.value.map((s) => s.size)))
const inUse = (s) => !!props.live[s.bench.path]?.programs.length
const busy = () => removal.task?.status === 'running'
</script>

<template>
  <div class="stats">
    <div><small>Sites</small><strong>{{ sites.length }}</strong></div>
    <div><small>Benches with sites</small><strong>{{ new Set(sites.map((s) => s.bench.path)).size }}</strong></div>
    <div><small>Site files</small><strong>{{ size(total) }}</strong></div>
  </div>
  <div class="filters">
    <input v-model="search" class="search" type="search" placeholder="Search site, bench or database" aria-label="Search sites" />
    <select v-model="order" aria-label="Sort sites">
      <option value="bench">By bench</option>
      <option value="size">Largest first</option>
    </select>
  </div>
  <DropSite v-if="dropping" :site="dropping" @close="dropping = null" />
  <div class="tablewrap">
    <table class="sites">
      <thead><tr><th>Site</th><th>Bench</th><th>Database</th><th class="num">Files size</th><th></th></tr></thead>
      <tbody>
        <tr v-for="s in shown" :key="s.path">
          <td><span class="sitename"><span class="chip"><Icon name="Sites" /></span><strong>{{ s.name }}</strong></span></td>
          <td>{{ s.bench.name }}</td>
          <td><code>{{ s.database || '—' }}</code></td>
          <td class="num">{{ size(s.size) }}<span class="share" aria-hidden="true"><i :style="{ width: `${(100 * s.size) / largest}%` }"></i></span></td>
          <td class="num">
            <button class="drop" :disabled="inUse(s) || busy()" :title="inUse(s) ? 'Stop the programs running in this bench first' : ''"
              :aria-label="`Drop ${s.name}`" @click="dropping = s"><Icon name="Cleanup" />Drop</button>
            <small v-if="inUse(s)" class="muted">Bench in use</small>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
  <p v-if="!shown.length">{{ sites.length ? 'No site matches your search.' : 'Nothing found. Add a folder on the Storage page.' }}</p>
</template>
