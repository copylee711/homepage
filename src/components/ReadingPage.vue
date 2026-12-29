<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { mountReading } from '../../backend/app/static/reading.js'
import { mountLive } from '../../backend/app/static/live.js'
import { bindReadingAccount } from '../reading-account'
import type { ReadingPage } from '../navigation'

const props = defineProps<{ page: ReadingPage }>()
const host = ref<HTMLElement>()
const lifetime = new AbortController()
onMounted(() => {
  const { signal } = lifetime
  const { nodes, slug, revision } = props.page
  document.body.dataset.slug = slug
  document.body.dataset.postRevision = revision
  document.documentElement.classList.add('js')
  host.value!.append(...nodes)
  mountReading(signal)
  mountLive(signal)
  void bindReadingAccount(signal)
  if (host.value!.querySelector('.prose .math')) {
    void import('../renderMath').then(({ renderMath }) => {
      if (!signal.aborted) renderMath()
    }).catch(() => { /* 加载失败时保留 TeX 原文 */ })
  }
})
onBeforeUnmount(() => {
  lifetime.abort()
  delete document.body.dataset.slug
  delete document.body.dataset.postRevision
})
</script>

<template>
  <div ref="host" />
</template>
