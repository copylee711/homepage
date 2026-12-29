<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { useTheme, type ThemeMode } from '../composables/useTheme'
import AppIcon from './AppIcon.vue'

const emit = defineEmits<{ open: [] }>()
const { mode, systemTheme, select } = useTheme()
const options = {
  system: { label: '跟随系统', icon: 'monitor' },
  light: { label: '浅色', icon: 'sun' },
  dark: { label: '深色', icon: 'moon' },
} as const
const root = ref<HTMLElement>()
const trigger = ref<HTMLButtonElement>()
const open = ref(false)

function outside(event: Event) {
  if (!root.value?.contains(event.target as Node)) close()
}
function close() {
  open.value = false
  document.removeEventListener('pointerdown', outside)
  document.removeEventListener('focusin', outside)
}
function toggle() {
  if (open.value) return close()
  emit('open')
  open.value = true
  document.addEventListener('pointerdown', outside)
  document.addEventListener('focusin', outside)
}
function dismiss() {
  close()
  trigger.value?.focus({ preventScroll: true })
}
function choose(value: ThemeMode, event: MouseEvent) {
  dismiss()
  select(value, event)
}
onBeforeUnmount(close)
</script>

<template>
  <div ref="root" class="picker" @keydown.esc="dismiss">
    <button ref="trigger" class="theme" type="button" :aria-expanded="open"
      :aria-label="'主题设置，当前' + options[mode].label" :title="'主题 · ' + options[mode].label" @click="toggle">
      <AppIcon :name="options[mode].icon" />
    </button>
    <Transition name="picker">
      <div v-if="open" class="choices" role="group" aria-label="主题模式">
        <button v-for="(item, value) in options" :key="value" type="button"
          :aria-pressed="mode === value" :data-mode="value" @click="choose(value, $event)">
          <AppIcon :name="item.icon" />
          {{ item.label }}
          <small v-if="value === 'system'">{{ options[systemTheme].label }}</small>
          <svg v-if="mode === value" class="check" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="m4 10 4 4 8-8" /></svg>
        </button>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.picker { position:relative; flex:none; align-self:center; color:var(--text-2); }
.picker button { display:flex; align-items:center; gap:9px; padding:0 10px; height:38px; border:0; border-radius:8px; color:inherit; background:none; font:500 14px var(--font); cursor:pointer; transition:background-color .15s, color .15s; }
.picker .theme { justify-content:center; width:36px; height:36px; padding:0; }
.picker svg { width:18px; height:18px; flex:none; }
.theme svg { width:20px; height:20px; transition:transform .22s var(--ease); }
.theme[aria-expanded=true] svg { transform:scale(.9); }
.picker button:hover, .theme[aria-expanded=true] { color:var(--text); background:var(--line); }
.choices { position:absolute; z-index:25; top:calc(100% + 8px); right:0; width:184px; padding:5px; border:1px solid var(--line); border-radius:13px; background:var(--surface); box-shadow:0 10px 36px -10px #0003; transform-origin:top right; }
.choices button { width:100%; }
.choices small { font-size:12px; color:var(--muted); }
.choices .check { margin-left:auto; width:16px; }
.choices button[aria-pressed=true] { color:var(--accent); background:var(--accent-soft); }
.picker-enter-active, .picker-leave-active { transition:opacity .14s, transform .18s var(--ease); }
.picker-enter-from, .picker-leave-to { opacity:0; transform:translateY(-4px) scale(.97); pointer-events:none; }
@media (pointer:coarse) { .choices button { height:44px; } }
</style>
