<script setup>
import { state, valid } from './store'
import Bench from './steps/Bench.vue'
import Apps from './steps/Apps.vue'
import Site from './steps/Site.vue'
import Data from './steps/Data.vue'
import Review from './steps/Review.vue'

const steps = [
  ['Bench', Bench], ['Apps', Apps], ['Site', Site], ['Company & Data', Data], ['Review & Create', Review],
]
const go = (i) => (state.step = i)
const next = () => {
  state.step++
  state.reached = Math.max(state.reached, state.step)
}
// A step is reachable once visited and while every step before it is still valid.
const reachable = (i) => i <= state.reached && [...Array(i).keys()].every(valid)
</script>

<template>
  <ol class="stepper">
    <li v-for="([name], i) in steps" :key="name" :class="{ current: i === state.step, done: i < state.step }">
      <button :disabled="!!state.job || !reachable(i)" @click="go(i)">
        <span>{{ i < state.step ? '✓' : i + 1 }}</span>{{ name }}
      </button>
    </li>
  </ol>
  <div class="step" :key="state.step"><component :is="steps[state.step][1]" /></div>
  <footer v-if="state.step < 4">
    <button class="secondary" :disabled="state.step === 0" @click="go(state.step - 1)">Back</button>
    <span v-if="!valid(state.step)" class="hint">Complete the fields above to continue.</span>
    <button class="primary" :disabled="!valid(state.step)" @click="next">Next</button>
  </footer>
</template>
