<script setup lang="ts">
import { onMounted } from 'vue'
import { account, loadAccount } from '../../account'
import { accountUrl, mainSite } from '../../drive'
import ThemePicker from '../ThemePicker.vue'

// 云盘子域名上回到主站；在主站 /drive 下则回到首页。
const home = mainSite || '/'
onMounted(() => { void loadAccount() })
const loginUrl = accountUrl()
const profileUrl = mainSite ? `${mainSite}/account` : '/account'
</script>

<template>
  <header class="top">
    <a class="brand" :href="mainSite ? '/' : '/drive'">Cloud</a>
    <div class="top-actions">
      <a class="back" :href="home">返回主页</a>
      <a class="avatar" :href="account ? profileUrl : loginUrl" :title="account ? account.name : '登录'" :aria-label="account ? `账户：${account.name}` : '登录'">
        <img v-if="account?.avatar" :src="account.avatar" alt="">
        <span v-else-if="account">{{ account.name.slice(0, 1).toUpperCase() }}</span>
        <svg v-else viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="8.5" r="3.5" /><path d="M5 19.5a7 7 0 0 1 14 0" /></svg>
      </a>
      <ThemePicker />
    </div>
  </header>
</template>

<style scoped>
.top { position:sticky; top:0; z-index:20; display:flex; align-items:center; justify-content:space-between; height:var(--header-h); padding:0 clamp(16px,3vw,32px); border-bottom:1px solid var(--line); background:var(--header-bg); -webkit-backdrop-filter:blur(16px); backdrop-filter:blur(16px); }
.brand { color:var(--accent); font-weight:700; font-size:18px; letter-spacing:-.02em; }
.top-actions { display:flex; align-items:center; gap:12px; }
.back { color:var(--muted); font-size:13px; transition:color .2s; }
.back:hover { color:var(--text); }
.avatar { display:grid; place-items:center; width:30px; height:30px; border-radius:50%; overflow:hidden; }
.avatar { border:1px solid var(--line); background:var(--surface); color:var(--text-2); font-weight:700; font-size:14px; }
.avatar img { width:100%; height:100%; object-fit:cover; }
.avatar svg { width:18px; height:18px; fill:none; stroke:currentColor; stroke-width:1.6; }
</style>
