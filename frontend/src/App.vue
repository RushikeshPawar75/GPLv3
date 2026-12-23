<script setup>
import { onMounted, ref, toRef } from 'vue'
import { api, load, newSite, state } from './store'
import Logo from './Logo.vue'
import Wizard from './Wizard.vue'
import Icon from './Icon.vue'
import Dashboard from './Dashboard.vue'
import Storage from './Storage.vue'
import Inventory from './Inventory.vue'
import Cleanup from './Cleanup.vue'
import Setup from './Setup.vue'
import History from './History.vue'
import Performance from './Performance.vue'
import Backups from './Backups.vue'
import Infrastructure from './Infrastructure.vue'
import RemovalProgress from './RemovalProgress.vue'
import RestoreProgress from './RestoreProgress.vue'
import BackupFiles from './BackupFiles.vue'
import NewSite from './NewSite.vue'

const groups = [['Monitor', ['Dashboard', 'Performance', 'Infrastructure', 'Storage', 'Cleanup']], ['Manage', ['System setup', 'New setup', 'Benches', 'Sites', 'Backups', 'Backup files', 'History']]]
const page = toRef(state, 'page')
const theme = ref(matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')
const apply = () => (document.documentElement.dataset.theme = theme.value)
const toggle = () => {
  theme.value = theme.value === 'dark' ? 'light' : 'dark'
  apply()
  api('settings', { theme: theme.value }).catch(() => {})
}
apply()
onMounted(async () => {
  load()
  const saved = await api('settings').catch(() => ({}))
  if (saved.theme) {
    theme.value = saved.theme
    apply()
  }
})
</script>

<template>
  <div class="shell">
    <div class="tasks"><RestoreProgress /><RemovalProgress /></div>
    <NewSite v-if="newSite.with" />
    <aside>
      <div class="brand">
        <Logo />
        <div><strong>BenchCraft</strong><small>Set up ERPNext, step by step</small></div>
      </div>
      <nav>
        <template v-for="[title, pages] in groups" :key="title">
          <span class="group">{{ title }}</span>
          <button v-for="p in pages" :key="p" :class="{ active: page === p }"
            :aria-current="page === p ? 'page' : undefined" @click="page = p"><Icon :name="p" />{{ p }}</button>
        </template>
      </nav>
      <button class="ghost" @click="toggle">{{ theme === 'dark' ? 'Light theme' : 'Dark theme' }}</button>
    </aside>
    <main>
      <div class="page" :key="page">
      <p v-if="state.error" class="bad" role="alert">{{ state.error }}</p>
      <template v-else-if="state.catalog">
        <Wizard v-if="page === 'New setup'" />
        <Dashboard v-else-if="page === 'Dashboard'" />
        <Storage v-else-if="page === 'Storage'" />
        <Setup v-else-if="page === 'System setup'" />
        <Cleanup v-else-if="page === 'Cleanup'" />
        <History v-else-if="page === 'History'" />
        <Performance v-else-if="page === 'Performance'" />
        <Backups v-else-if="page === 'Backups'" />
        <BackupFiles v-else-if="page === 'Backup files'" />
        <Infrastructure v-else-if="page === 'Infrastructure'" />
        <Inventory v-else-if="page === 'Benches' || page === 'Sites'" :key="page" :page="page" />
      </template>
      </div>
    </main>
  </div>
</template>
