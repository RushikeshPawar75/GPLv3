<script setup>
import { defineAsyncComponent, onMounted, onUnmounted, ref } from 'vue'
import { api } from './store'
import { inventory } from './inventory'
const Terminal = defineAsyncComponent(() => import('./Terminal.vue'))

const props = defineProps({ path: String, name: String })
defineEmits(['close'])
const lines = ref([])
const error = ref('')
let last = ''
let timer
let alive = true

async function refresh() {
  try {
    const { text } = await api('benches/log', { path: props.path, extra_folders: inventory.extra })
    if (text !== last) {
      last = text
      lines.value = text.replace(/\r\n/g, '\n').replace(/\n$/, '').split('\n').filter(Boolean)
    }
  } catch (e) {
    error.value = e.message
  }
  if (alive) timer = setTimeout(refresh, 2000)
}
onMounted(refresh)
onUnmounted(() => {
  alive = false
  clearTimeout(timer)
})
</script>

<template>
  <h2>Log of {{ name }} <button class="link" @click="$emit('close')">Close</button></h2>
  <p v-if="error" class="bad" role="alert">⚠ {{ error }}</p>
  <p class="muted">Output of the bench since it was last started from BenchCraft.</p>
  <Terminal :lines="lines" />
</template>
