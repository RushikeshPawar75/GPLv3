<script setup>
import { size } from './format'
defineProps({ state: Object }) // { web, port, programs }
const since = (t) => new Date(t * 1000).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
</script>

<template>
  <p v-if="!state.web" class="muted">The web server on port {{ state.port }} is not running, so the site is not available.
    These programs are working inside the bench folder.</p>
  <ul class="proglist">
    <li v-for="p in state.programs" :key="p.pid">
      <strong>{{ p.name }}</strong>
      <small> · process {{ p.pid }} · since {{ since(p.since) }} · {{ size(p.memory) }}<template v-if="p.ports.length"> · port {{ p.ports.join(', ') }}</template><template v-if="p.folder !== '.'"> · in {{ p.folder }}</template></small>
      <code>{{ p.command }}</code>
    </li>
  </ul>
</template>
