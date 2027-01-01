<script setup lang="ts">
import { onMounted, ref } from 'vue'
const props = defineProps<{ api: <T>(path: string, method?: string, data?: unknown) => Promise<T> }>()
type Policy = {
  enabled: boolean
  provider: string
  model: string
  daily: number
  rate: number
  hasKey: boolean
  overrides: { email: string; daily: number }[]
}
const config = ref<Policy>(),
  busy = ref(false),
  error = ref(''),
  notice = ref(''),
  key = ref(''),
  remove = ref(false)
async function update(save = false) {
  if (busy.value) return
  busy.value = true
  error.value = notice.value = ''
  try {
    config.value = await props.api<Policy>(
      '/api/admin/permissions/bot',
      save ? 'PUT' : 'GET',
      save ? { ...config.value, key: key.value, deleteKey: remove.value } : undefined,
    )
    remove.value = false
    if (save) notice.value = '站点设置已生效'
  } catch (e) {
    error.value = e instanceof Error ? e.message : '读取失败'
  } finally {
    busy.value = false
    key.value = ''
  }
}
function reset() {
  remove.value = true
  key.value = ''
}
onMounted(() => update())
</script>
<template>
  <section class="admin-panel">
    <h2>站点模型</h2>
    <p class="field-hint">
      账户页和编辑器共用，个人密钥不计入站点额度。按北京时间每日零点重置，每次成功回答计一次。
    </p>
    <form v-if="config" @submit.prevent="update(true)">
      <fieldset :disabled="busy">
        <label class="row"><input type="checkbox" v-model="config.enabled" />启用站点模型</label>
        <div class="pair">
          <label
            >服务<select v-model="config.provider" @change="reset">
              <option value="deepseek">DeepSeek</option>
              <option value="openai">OpenAI</option>
            </select></label
          >
          <label
            >模型 ID<input v-model.trim="config.model" :required="config.enabled" maxlength="96"
          /></label>
        </div>
        <label
          >站点 API Key · {{ config.hasKey && !remove ? '已加密保存' : '未配置'
          }}<input
            type="password"
            autocomplete="new-password"
            placeholder="更换服务需重新填写密钥"
            minlength="8"
            maxlength="512"
            v-model.trim="key"
            @input="remove = false"
            :required="config.enabled && (!config.hasKey || remove)"
        /></label>
        <button type="button" v-if="config.hasKey && !remove" @click="reset">移除密钥</button>
        <div class="pair">
          <label
            >每账户每日次数<input type="number" v-model.number="config.daily" required min="0" max="10000"
          /></label>
          <label
            >每账户每分钟请求上限<input type="number" v-model.number="config.rate" required min="1" max="60"
          /></label>
        </div>
        <h3>单独分配</h3>
        <p class="field-hint">
          填 0 可停用某个账户。默认次数设为 0 时，仅向单独分配的账户开放。移除条目将恢复默认。
        </p>
        <div v-for="(item, i) in config.overrides" :key="i" class="row">
          <label>账户邮箱<input type="email" v-model.trim="item.email" required /></label>
          <label
            >每日次数<input type="number" min="0" max="10000" v-model.number="item.daily" required
          /></label>
          <button type="button" @click="config.overrides.splice(i, 1)">移除</button>
        </div>
        <div class="row">
          <button type="button" @click="config.overrides.push({ email: '', daily: config.daily })">
            添加账户
          </button>
          <button class="primary">保存站点设置</button><span role="status">{{ notice }}</span>
        </div>
      </fieldset>
    </form>
    <p role="alert" v-if="error">{{ error }}</p>
    <button v-if="error" @click="update()">重新加载</button>
  </section>
</template>
<style scoped>
fieldset {
  display: grid;
  gap: 18px;
  min-width: 0;
  padding: 20px 0;
  border: none;
  max-width: 720px;
}
.row,
.pair {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  flex-direction: row;
}
.row label,
.pair label {
  flex: 1 1 150px;
  min-width: 0;
}
select {
  border: 1px solid var(--field-line);
  border-radius: 10px;
  color: var(--text);
  background: var(--bg);
  padding: 9px;
  font: inherit;
}
[role='alert'] {
  color: #c65353;
}
</style>
