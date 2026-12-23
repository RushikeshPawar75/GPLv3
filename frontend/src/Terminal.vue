<script setup>
// A read-only terminal for command output. It takes no input, so nothing can be typed into a shell.
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Terminal } from '@xterm/xterm'
import { FitAddon } from '@xterm/addon-fit'
import { SearchAddon } from '@xterm/addon-search'
import '@xterm/xterm/css/xterm.css'
import { api } from './store'

const props = defineProps({
  lines: { type: Array, required: true },
  total: Number, // lines ever produced, when older ones have been dropped from "lines"
  id: String,
})

const box = ref(null)
const query = ref('')
const note = ref('')
let terminal
let fit
let search
let observer
let written = 0
let onProgress = false // the last line written is a progress line, still under the cursor

function draw() {
  const total = props.total ?? props.lines.length
  const first = total - props.lines.length // number of the oldest line we were given
  // Without a running count the lines are a whole new text, so start again.
  if (props.total === undefined || total < written) reset()
  let from = onProgress ? written - 1 : written
  from = Math.max(from, first)
  if (onProgress) terminal.write('\r\x1b[2K')
  for (let i = from; i < total; i++) {
    const line = props.lines[i - first]
    onProgress = line.endsWith('\r')
    terminal.write(onProgress ? line.slice(0, -1) + (i < total - 1 ? '\r\x1b[2K' : '') : line + '\r\n')
  }
  written = total
}
function reset() {
  terminal.reset()
  written = 0
  onProgress = false
}

const plain = () => props.lines.map((l) => l.replace(/\r$/, '')).join('\n').replace(/\x1b\[[0-?]*[ -/]*[@-~]/g, '')

async function copy() {
  const text = terminal.getSelection() || plain()
  try {
    await navigator.clipboard.writeText(text)
  } catch {
    const area = Object.assign(document.createElement('textarea'), { value: text })
    document.body.append(area)
    area.select()
    const ok = document.execCommand('copy')
    area.remove()
    if (!ok) return (note.value = 'Could not copy. Select the text and press Ctrl+Shift+C.')
  }
  note.value = '✓ Copied'
}
async function save() {
  try {
    note.value = `✓ Saved to ${(await api('logs/save', { text: plain() })).path}`
  } catch (e) {
    note.value = e.message
  }
}
const find = (back) => {
  if (!query.value) return
  const found = back ? search.findPrevious(query.value) : search.findNext(query.value)
  note.value = found ? '' : 'Not found'
}

onMounted(() => {
  terminal = new Terminal({
    disableStdin: true, convertEol: true, scrollback: 20000, fontSize: 12.5, cursorInactiveStyle: 'none',
    fontFamily: 'ui-monospace, "Ubuntu Mono", "DejaVu Sans Mono", monospace',
    theme: { background: '#0f172a', foreground: '#e2e8f0', cursor: '#0f172a', selectionBackground: '#4f46e580' },
  })
  fit = new FitAddon()
  search = new SearchAddon()
  terminal.loadAddon(fit)
  terminal.loadAddon(search)
  // Ctrl+C and Ctrl+Shift+C copy the selection.
  terminal.attachCustomKeyEventHandler((e) => {
    if (e.type === 'keydown' && e.ctrlKey && e.code === 'KeyC') copy()
    return false
  })
  terminal.open(box.value)
  observer = new ResizeObserver(() => box.value.clientWidth && fit.fit())
  observer.observe(box.value)
  draw()
})
onBeforeUnmount(() => {
  observer.disconnect()
  terminal.dispose()
})
watch(() => props.id, () => (reset(), draw()))
watch(() => [props.total, props.lines], () => draw())
</script>

<template>
  <div class="console">
    <div class="toolbar">
      <input v-model="query" type="search" placeholder="Search the log" aria-label="Search the log" @keydown.enter="find($event.shiftKey)" />
      <button type="button" @click="find(true)" aria-label="Previous match">↑</button>
      <button type="button" @click="find(false)" aria-label="Next match">↓</button>
      <span class="note" role="status">{{ note }}</span>
      <button type="button" @click="copy">Copy</button>
      <button type="button" @click="save">Save to file</button>
    </div>
    <div ref="box" class="screen"></div>
  </div>
</template>
