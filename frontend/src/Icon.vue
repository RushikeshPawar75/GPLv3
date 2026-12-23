<script setup>
defineProps({ name: String })
const paths = {
  Dashboard: 'M3 3h8v8H3zM13 3h8v5h-8zM13 10h8v11h-8zM3 13h8v8H3z',
  Storage: 'M4 6c0-4 16-4 16 0s-16 4-16 0v12c0 4 16 4 16 0V6M4 12c0 4 16 4 16 0',
  Cleanup: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5',
  'System setup': 'M4 5h16v11H4zM2 20h20M9 11l2 2 4-4',
  'New setup': 'M12 4v16M4 12h16',
  Benches: 'M3 8h18M5 8v11M19 8v11M3 8l2-3h14l2 3M5 14h14',
  Sites: 'M12 3a9 9 0 100 18 9 9 0 000-18M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18',
  Backups: 'M4 7h16v13H4zM3 4h18v3H3zM10 11h4',
  Infrastructure: 'M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.500L12 12l8-4.500M12 12v9',
  History: 'M4 12a8 8 0 1 0 2.5-5.8M4 4v4h4M12 8v4l3 2',
  Processor: 'M7 7h10v10H7zM10 2v3M14 2v3M10 19v3M14 19v3M2 10h3M2 14h3M19 10h3M19 14h3',
  Memory: 'M3 7h18v10H3zM7 7v10M11 7v10M15 7v10M6 17v3M18 17v3',
  Swap: 'M7 4L3 8l4 4M3 8h14M17 12l4 4-4 4M21 16H7',
  Disk: 'M4 6h16v12H4zM4 13h16M8 15.500h.1M11 15.500h.1',
  Performance: 'M12 13l4-5M4 18a9 9 0 1116 0zM12 13a1 1 0 100 .1',
  Apps: 'M3 5h18v14H3zM3 9h18M6 7h.1M9 7h.1',
  'Backup files': 'M6 3h9l4 4v14H6zM15 3v4h4M12 11v6M9.5 14.500L12 17l2.500-2.500',
  Logs: 'M6 3h9l4 4v14H6zM9 11h7M9 15h7',
  Settings: 'M4 7h9M19 7h1M4 17h1M11 17h9M16 4v6M8 14v6',
}
</script>

<template>
  <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8"
    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path :d="paths[name]" /></svg>
</template>
