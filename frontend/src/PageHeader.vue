<script setup>
import Icon from './Icon.vue'
defineProps({ icon: String, title: String, text: String })
</script>

<template>
  <header class="pagehead">
    <span class="mark"><Icon :name="icon" /></span>
    <div><h1>{{ title }}</h1><p>{{ text }}</p></div>
    <div class="tools"><slot /></div>
  </header>
</template>
