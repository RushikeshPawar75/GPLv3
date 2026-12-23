<script setup>
import { onMounted, ref } from 'vue'
import { load, state } from './store'
import Logo from './Logo.vue'
import Wizard from './Wizard.vue'
import Pages from './Pages.vue'
import Icon from './Icon.vue'
import Dashboard from './Dashboard.vue'
import Storage from './Storage.vue'
import Inventory from './Inventory.vue'
import Cleanup from './Cleanup.vue'
import Setup from './Setup.vue'

const groups = [['Monitor', ['Dashboard', 'Storage', 'Cleanup']], ['Manage', ['System setup', 'New setup', 'Benches', 'Sites']], ['Coming soon', ['Backups', 'Logs', 'Settings']]]
const page = ref('Dashboard')
const theme = ref(matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')
const apply = () => (document.documentElement.dataset.theme = theme.value)
const toggle = () => {
  theme.value = theme.value === 'dark' ? 'light' : 'dark'
  apply()
}
apply()
onMounted(load)
</script>

<template>
  <div class="shell">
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
        <Inventory v-else-if="page === 'Benches' || page === 'Sites'" :key="page" :page="page" />
        <Pages v-else :page="page" />
      </template>
      </div>
    </main>
  </div>
</template>
