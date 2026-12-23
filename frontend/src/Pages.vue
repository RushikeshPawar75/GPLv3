<script setup>
defineProps({ page: String })
const about = {
  Backups: 'Backup and restore will be here.',
  Logs: 'Logs from past installations and running benches will be here.',
  Settings: 'Default folders and preferences will be here.',
}
</script>

<template>
  <h1>{{ page }}</h1>
  <div class="panel empty">
    <p>{{ about[page] }}</p>
    <small>Not part of this preview.</small>
  </div>
</template>
