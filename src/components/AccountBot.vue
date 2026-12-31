<script setup lang="ts">
import { onMounted, ref, computed } from 'vue'
import { accountApi } from '../account'

type Profile = {
  bot: string
  version: number
  name: string
  avatar: string
  instructions: string
  memory: boolean
  memories: string[]
  source: 'personal' | 'site'
  provider: string
  model: string
  hasKey: boolean
  site: { provider: string; model: string; limit: number; remaining: number }
}
const data = ref<Profile>()
const busy = ref(false),
  message = ref(''),
  key = ref(''),
  memory = ref(''),
  original = ref(''),
  remove = ref(false),
  draft = ref(''),
  reply = ref('')
const changed = computed(
  () => !!data.value && (original.value !== JSON.stringify(data.value) || !!key.value || remove.value),
)
function refresh(p: Profile) {
  data.value = p
  original.value = JSON.stringify(p)
  key.value = ''
  remove.value = false
}
async function action(task: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  message.value = ''
  try {
    await task()
  } catch (e) {
    message.value = e instanceof Error ? e.message : '服务暂不可用'
  } finally {
    busy.value = false
  }
}
function add(text: string) {
  const d = data.value
  if (!d || !text.trim() || text.trim().length > 160 || d.memories.length >= 30) return
  if (!d.memories.includes(text.trim())) d.memories.push(text.trim())
  memory.value = ''
}
function save() {
  return action(async () => {
    const d = data.value!
    if (memory.value.trim()) add(memory.value)
    const payload = { ...d, key: key.value, deleteKey: remove.value }
    key.value = ''
    refresh(await accountApi<Profile>('/bot', 'PUT', payload))
    message.value = '已保存。重新打开编辑器助手即可使用最新配置。'
  })
}
function changeProvider() {
  if (!data.value) return
  data.value.model = data.value.provider === 'deepseek' ? 'deepseek-flash' : 'gpt-4.1-mini'
  key.value = ''
  if (data.value.hasKey) remove.value = true
}
function ask() {
  return action(async () => {
    const d = data.value!
    const res = await accountApi<{ answer: string; remaining: number }>('/bot/ask', 'POST', {
      bot: d.bot,
      version: d.version,
      prompt: draft.value,
      memories: d.memory
        ? d.memories.slice(-3).map((_, i) => d.memories.length - Math.min(3, d.memories.length) + i)
        : [],
    })
    reply.value = res.answer
    d.site.remaining = res.remaining
    original.value = JSON.stringify(d)
  })
}
onMounted(() => action(async () => refresh(await accountApi<Profile>('/bot'))))
</script>
<template>
  <div class="bot">
    <p role="status" v-if="!data">{{ message || '正在载入账户助手…' }}</p>
    <form v-else @submit.prevent="save">
      <fieldset :disabled="busy">
        <header>
          <b>{{ data.avatar }}　{{ data.name }}</b
          ><span>个人助手 · 所有文档共用</span>
        </header>
        <div class="pair">
          <label>头像符号<input v-model="data.avatar" maxlength="8" required /></label
          ><label>名称<input v-model="data.name" maxlength="24" required /></label>
        </div>
        <label
          >工作偏好<textarea
            v-model="data.instructions"
            maxlength="600"
            rows="2"
            placeholder="例如，论文请用中文回答，保留原有公式与参考文献编号。"
          />
        </label>
        <h3>模型与费用</h3>
        <div class="choices">
          <label><input type="radio" v-model="data.source" value="personal" />个人密钥</label>
          <label
            ><input
              type="radio"
              v-model="data.source"
              value="site"
              :disabled="!data.site.limit"
            />站点额度</label
          >
        </div>
        <small v-if="data.site.limit"
          >{{ data.site.provider }} · {{ data.site.model }} · 今日剩余 {{ data.site.remaining }} /
          {{ data.site.limit }} 次，北京时间零点重置</small
        >
        <small v-else>站点尚未提供公共额度。</small>
        <template v-if="data.source === 'personal'">
          <div class="pair">
            <label
              >服务<select v-model="data.provider" @change="changeProvider">
                <option value="deepseek">DeepSeek</option>
                <option value="openai">OpenAI</option>
              </select></label
            >
            <label>模型 ID<input v-model="data.model" required maxlength="96" /></label>
          </div>
          <label
            >API Key · {{ data.hasKey && !remove ? '已加密保存' : '未配置'
            }}<input
              v-model.trim="key"
              type="password"
              autocomplete="new-password"
              minlength="8"
              maxlength="512"
              @input="remove = false"
              :placeholder="data.hasKey && !remove ? '留空保持不变，输入新密钥替换' : '粘贴个人密钥'"
          /></label>
          <small>保存后不回显，费用由个人服务账户承担。切换服务会移除旧服务密钥。</small>
        </template>
        <button
          v-if="data.hasKey && !remove"
          type="button"
          @click="remove = true; key = ''"
        >
          移除个人密钥
        </button>
        <small v-if="remove">保存后将删除本站保存的旧密钥，不影响服务商处的密钥。</small>
        <h3>个人记忆</h3>
        <label class="toggle"><input type="checkbox" v-model="data.memory" /> 使用个人记忆</label>
        <small
          >默认开启，只保存你主动添加的内容。每次最多携带三条，关闭后保留记录但不再发送。团队正文不会自动写入。</small
        >
        <div v-for="(_, i) in data.memories" :key="i" class="line">
          <input v-model="data.memories[i]" :aria-label="'记忆 ' + (i + 1)" maxlength="160" required /><button
            type="button"
            @click="data.memories.splice(i, 1)"
          >
            删除
          </button>
        </div>
        <div class="line" v-if="data.memories.length < 30">
          <input
            v-model="memory"
            maxlength="160"
            placeholder="添加长期偏好或常用术语"
            @keydown.enter.prevent="add(memory)"
          /><button type="button" @click="add(memory)">添加</button>
        </div>
        <div class="line">
          <button class="primary" type="submit">保存助手</button><span role="status">{{ message }}</span>
        </div>
        <h3>和助手对话</h3>
        <textarea
          v-model="draft"
          aria-label="给助手的消息"
          rows="3"
          maxlength="1200"
          placeholder="向同一个账户助手提问"
        />
        <small
          >仅发送本次问题、工作偏好{{ data.memory ? '和最后三条个人记忆' : '' }}至
          {{ data.source === 'site' ? data.site.provider : data.provider }}。对话不自动保存。</small
        >
        <div class="line">
          <button class="primary" type="button" :disabled="changed || !draft.trim()" @click="ask">
            {{ busy ? '处理中…' : '发送' }}</button
          ><button
            type="button"
            @click="reply = ''; draft = ''"
          >
            清空</button
          ><small v-if="changed">请先保存更改</small>
        </div>
        <p v-if="reply" class="reply">{{ reply }}</p>
      </fieldset>
    </form>
  </div>
</template>
<style scoped>
.bot {
  max-width: 700px;
  color: var(--text);
  margin-top: 20px;
  font-size: 14px;
}
fieldset {
  padding: 0;
  border: 0;
  display: grid;
  gap: 14px;
  min-width: 0;
  grid-template-columns: minmax(0, 1fr);
}
header,
.line,
.choices,
.toggle,
.choices label {
  display: flex;
  gap: 10px;
  align-items: center;
}
header {
  justify-content: space-between;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--line);
}
header b {
  font-size: 20px;
  overflow-wrap: anywhere;
}
header span,
small {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
}
h3 {
  font-size: 16px;
  margin: 12px 0 0;
}
.pair {
  display: grid;
  grid-template-columns: minmax(116px, 1fr) minmax(0, 3fr);
  gap: 12px;
}
label {
  display: grid;
  gap: 6px;
  min-width: 0;
}
input:not([type='checkbox'], [type='radio']),
select,
textarea,
button {
  min-width: 0;
  box-sizing: border-box;
  font: inherit;
  background: var(--surface);
  color: inherit;
  padding: 10px 12px;
  border: 1px solid #8896aa66;
  border-radius: 9px;
}
input:not([type='checkbox'], [type='radio']),
textarea,
select {
  width: 100%;
}
input[type='checkbox'],
input[type='radio'] {
  width: auto;
}
button {
  width: max-content;
  cursor: pointer;
  flex: none;
}
button.primary {
  background: #155dba;
  color: white;
}
button:disabled {
  opacity: 0.55;
  cursor: default;
}
.reply {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  line-height: 1.75;
  padding: 16px;
  background: var(--bg-tint);
  border-radius: 12px;
}
</style>
