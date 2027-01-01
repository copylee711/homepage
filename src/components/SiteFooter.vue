<script setup lang="ts">
import { features } from '../account'

// 协议在主站账户页查看；在云盘子域名上跳回主站。
const termsUrl = `${location.hostname.startsWith('cloud.') ? location.origin.replace('//cloud.', '//') : ''}/account?view=terms`
import { site } from '../content'
import SocialLinks from './SocialLinks.vue'

const year = new Date().getFullYear()
</script>

<template>
  <footer v-if="site" class="reading-footer">
    <div class="container">
      <div class="reading-footer-main">
        <nav class="links" aria-label="页脚导航">
          <a v-if="!site.socials?.some(item => item.platform === 'github')" :href="`https://github.com/${site.github}`" target="_blank" rel="noopener">GitHub</a>
          <a href="/posts">Articles</a>
          <a href="/notes">Notes</a>
          <a href="/feed.xml">RSS</a>
          <a v-if="features.drive" :href="site.cloud" target="_blank" rel="noopener">Cloud</a>
          <a class="to-top" href="#top">Back to top <span aria-hidden="true">↑</span></a>
        </nav>
        <SocialLinks :socials="site.socials ?? []" />
      </div>

      <div class="contact-links">
        <a href="mailto:copy@copylee.cn">技术交流与合作 <span>copy@copylee.cn</span></a>
        <a href="mailto:support@copylee.cn">产品支持与反馈 <span>support@copylee.cn</span></a>
      </div>

      <div class="reading-legal">
        <span class="reading-copyright">
          © {{ year }} {{ site.name }}<a href="/privacy">隐私政策</a><a v-if="features.drive || features.images" :href="termsUrl">云盘与图床协议</a>
        </span>
        <span v-if="site.icp || site.police.text" class="reading-beian">
          <a v-if="site.icp" href="https://beian.miit.gov.cn/" target="_blank" rel="noopener">
            {{ site.icp }}
          </a>
          <a
            v-if="site.police.text"
            class="reading-police"
            :href="`https://beian.mps.gov.cn/#/query/webSearch?code=${site.police.code}`"
            target="_blank"
            rel="noreferrer"
          >
            <img src="/beian-police.png" alt="" width="14" height="16">{{ site.police.text }}
          </a>
        </span>
      </div>
    </div>
  </footer>
</template>

<style scoped>
.reading-footer { margin-top:clamp(24px,4vw,48px); }
</style>
