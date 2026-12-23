<script setup>
import { computed, ref } from 'vue'
import { errors, form, state, toggleApp } from '../store'
import Field from '../Field.vue'
import RefPicker from '../RefPicker.vue'

let key = 0
const add = () => form.custom_apps.push({ key: ++key + Date.now(), url: '', branch: '', repo: '' })
// Branches are read once the address field is left, not on every keystroke.
const lookup = (c, i) => {
  const url = errors.value[1][`url${i}`] ? '' : c.url
  if (url !== c.repo) Object.assign(c, { repo: url, branch: '' })
}
const search = ref('')
const shown = computed(() => {
  const q = search.value.trim().toLowerCase()
  return state.catalog.apps.filter((a) => `${a.name} ${a.about}`.toLowerCase().includes(q))
})
const names = (ids) => ids.map((id) => state.catalog.apps.find((a) => a.id === id).name).join(', ')
</script>

<template>
  <h1>Choose apps</h1>
  <p class="lead">Pick your apps, then the branch or exact release for each one.</p>
  <div class="appgrid">
    <div class="app picked">
      <label><input type="checkbox" checked disabled />
        <strong>{{ state.catalog.frappe.name }}</strong><small>Always installed</small></label>
      <RefPicker v-model="form.refs.frappe" :url="state.catalog.frappe.url" label="Frappe" />
    </div>
  </div>
  <input v-model="search" class="search" type="search" aria-label="Search apps" placeholder="Search apps" />
  <p>{{ form.apps.length }} selected{{ form.apps.length ? `: ${names(form.apps)}` : '' }}</p>
  <div class="appgrid">
    <div v-for="a in shown" :key="a.id" class="app" :class="{ picked: form.apps.includes(a.id) }">
      <label>
        <input type="checkbox" :checked="form.apps.includes(a.id)" @change="toggleApp(a.id)" />
        <strong>{{ a.name }}</strong>
        <small>{{ a.about }}<template v-if="a.requires.length"> · needs {{ names(a.requires) }}</template></small>
      </label>
      <RefPicker v-if="form.apps.includes(a.id)" v-model="form.refs[a.id]" :url="a.url" :label="a.name" />
    </div>
  </div>
  <h2>Custom apps</h2>
  <div v-for="(c, i) in form.custom_apps" :key="c.key" class="custom">
    <Field v-model="c.url" label="Git repository URL" :error="errors[1][`url${i}`]" @focusout="lookup(c, i)" />
    <div class="field">
      <label>Branch or release</label>
      <RefPicker v-if="c.repo && c.repo === c.url" :key="c.repo" v-model="c.branch" :url="c.repo" label="Custom app" :note="false" />
      <small v-else>Enter the address first.</small>
    </div>
    <button class="secondary" @click="form.custom_apps.splice(i, 1)">Remove</button>
  </div>
  <button class="secondary" @click="add">+ Add app from Git</button>
</template>
