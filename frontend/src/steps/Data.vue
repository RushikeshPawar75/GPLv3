<script setup>
import { errors, form } from '../store'
import Field from '../Field.vue'

const modes = [
  ['auto', 'Auto create', 'A realistic company with chart of accounts, warehouses, items, customers, suppliers and sample transactions.'],
  ['manual', 'Manual setup', 'An empty site. Set up the company and master data yourself in ERPNext.'],
]
</script>

<template>
  <h1>Company and data</h1>
  <p class="lead">Start with demo data to explore, or with a clean site.</p>
  <div class="cards">
    <label v-for="[id, title, about] in modes" :key="id" class="card wide" :class="{ picked: form.data_mode === id }">
      <input v-model="form.data_mode" type="radio" name="mode" :value="id" />
      <strong>{{ title }}</strong>
      <small>{{ about }}</small>
    </label>
  </div>
  <p v-if="errors[3].data_mode" class="bad">⚠ {{ errors[3].data_mode }}</p>
  <div v-if="form.data_mode === 'auto'" class="grid">
    <Field v-model="form.company_name" label="Company name" :error="errors[3].company_name" />
  </div>
</template>
