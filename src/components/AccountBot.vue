<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref, computed } from 'vue'
import '../styles/admin-panel.css'
const upload = ref<HTMLInputElement>()
import { accountApi } from '../account'

type Profile = {
  bot: string
  version: number
  name: string
  avatar: string
  avatarImage: string
  context: boolean
  history: { id: string; prompt: string; answer: string; archived?: boolean }[]
  auto: string[]
  instructions: string
  memory: boolean
  memories: string[]
  source: 'personal' | 'site'
  provider: string
  model: string
  hasKey: boolean
  site: { version: number; provider: string; model: string; limit: number; remaining: number }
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
function save(extra: Record<string, unknown> = {}) {
  return action(async () => {
    const d = data.value!
    if (memory.value.trim()) add(memory.value)
    const payload = { ...d, ...extra, history: undefined, key: key.value, deleteKey: remove.value }
    key.value = ''
    refresh(await accountApi<Profile>('/bot', 'PUT', payload))
    message.value = '已保存'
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
    const res = await accountApi<{ answer: string; profile: Profile }>('/bot/ask', 'POST', {
      bot: d.bot,
      shared: true,
      policyVersion: d.site.version,
      version: d.version,
      prompt: draft.value,
      memories: d.memory
        ? d.memories.slice(-3).map((_, i) => d.memories.length - Math.min(3, d.memories.length) + i)
        : [],
    })

    refresh(res.profile)
    reply.value =
      res.profile.history.at(-1)?.prompt === draft.value && res.profile.history.at(-1)?.answer === res.answer
        ? ''
        : res.answer
    draft.value = ''
  })
}
const tab = ref('对话')
const current = computed(() => (data.value?.source === 'site' ? data.value.site : data.value))
const ready = computed(() =>
  data.value?.source === 'site' ? !!data.value.site.remaining : data.value?.hasKey,
)
function removeKey() {
  remove.value = true
  key.value = ''
}
function reload() {
  if (!busy.value && !changed.value) void action(async () => refresh(await accountApi<Profile>('/bot')))
}
function discard() {
  refresh(JSON.parse(original.value))
  memory.value = ''
  reload()
}
function choose(event: Event) {
  const target = event.target as HTMLInputElement
  const file = target.files?.[0]
  target.value = ''
  if (!file) return
  if (file.size > 2_000_000) {
    message.value = '请选择 2 MB 以内的图片'
    return
  }
  const reader = new FileReader()
  reader.onload = () => {
    if (data.value) data.value.avatarImage = String(reader.result)
  }
  reader.readAsDataURL(file)
}
function erase() {
  if (confirm('清空所有近期对话？已保存的记忆会保留。')) {
    reply.value = ''
    void save({ clearHistory: true })
  }
}
onMounted(() => {
  reload()
  window.addEventListener('focus', reload)
})
onBeforeUnmount(() => window.removeEventListener('focus', reload))
</script>
<template>
  <section class="bot admin-panel">
    <template v-if="data">
      <header>
        <div class="face">
          <img v-if="data.avatarImage" :src="data.avatarImage" alt="助手头像" /><span v-else>{{
            data.avatar
          }}</span>
        </div>
        <div class="identity">
          <h2>{{ data.name }}</h2>
          <small
            >{{ current?.model || '待配置' }} ·
            {{ data.source === 'site' ? '站点剩余 ' + data.site.remaining + ' 次' : '个人密钥' }}</small
          >
        </div>
        <nav>
          <button
            v-for="item in ['对话', '记忆', '设置']"
            :key="item"
            @click="tab = item"
            :aria-pressed="tab === item"
          >
            {{ item }}
          </button>
        </nav>
      </header>
      <fieldset :disabled="busy">
        <section v-if="tab === '对话'" class="stack">
          <div v-if="!ready" class="line">
            <small>尚无可用额度，请检查模型和密钥。</small><button @click="tab = '设置'">配置模型</button>
          </div>
          <div v-if="data.history.length" class="line">
            <small>近期对话 · {{ data.history.length }} / 16</small><button @click="erase">清空对话</button>
          </div>
          <div class="thread" v-if="data.history.length">
            <article v-for="t in [...data.history].reverse()" :key="t.id">
              <strong>{{ t.prompt }}</strong>
              <p>{{ t.answer }}</p>
              <small v-if="t.archived">已退出上下文</small
              ><button @click="save({ deleteTurn: t.id })">删除对话</button>
            </article>
          </div>
          <p v-if="reply" class="reply">{{ reply }}</p>
          <textarea
            v-model="draft"
            aria-label="给助手的消息"
            rows="4"
            maxlength="1200"
            placeholder="接着上次的讨论，或告诉我你的工作习惯…"
            @keydown.ctrl.enter.prevent="ready && !changed && draft.trim() && ask()"
          />
          <small
            >发送至 {{ current?.provider }} ·
            {{ data.memory ? '自动整理偏好，附带最近 3 条记忆' : '记忆已关闭' }} ·
            {{
              data.context ? '保存最近 16 轮，附带最近 4 轮' : '不保存或引用对话'
            }}。请勿输入敏感信息。</small
          >
          <div class="line">
            <button class="primary" @click="ask" :disabled="!ready || changed || !draft.trim()">
              {{ busy ? '处理中…' : '发送' }}</button
            ><small>{{ changed ? '请先保存修改' : 'Ctrl + Enter' }}</small>
          </div>
        </section>
        <section v-else-if="tab === '记忆'" class="stack">
          <label class="toggle"><input type="checkbox" v-model="data.context" />跨会话对话</label>
          <small
            >账户和编辑器共享近期对话。关闭后停止保存和引用，已有记录可在对话中删除。含选区的问答不会保存。</small
          >
          <label class="toggle"><input type="checkbox" v-model="data.memory" />自动整理与使用记忆</label>
          <small
            >从你的问题中提取偏好，最多 30
            条。关闭后保留记录，停止提取和引用。修改或删除记忆后，先前对话仍可查看，后续不再发送。</small
          >
          <div v-for="(m, i) in data.memories" :key="i" class="line">
            <small>{{ data.auto.includes(m) ? '自动' : '手动' }}</small>
            <input v-model="data.memories[i]" maxlength="160" :aria-label="'记忆 ' + (i + 1)" /><button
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
            /><button @click="add(memory)">添加</button>
          </div>
        </section>
        <section v-else class="stack">
          <div class="line">
            <button @click="upload?.click()">上传头像</button
            ><input
              hidden
              ref="upload"
              type="file"
              accept="image/png,image/jpeg,image/webp"
              @change="choose"
            /><button v-if="data.avatarImage" @click="data.avatarImage = ''">恢复符号</button
            ><small>JPG、PNG 或 WebP，最多 2 MB</small>
          </div>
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
          <button v-if="data.hasKey && !remove" type="button" @click="removeKey">移除个人密钥</button>
          <small v-if="remove">保存后将删除本站保存的旧密钥，不影响服务商处的密钥。</small>
        </section>
        <div v-if="tab !== '对话' || changed" class="line actions">
          <button class="primary" @click="save()">保存助手</button
          ><button v-if="changed" @click="discard">放弃修改</button>
        </div>
      </fieldset>
    </template>
    <div role="status" class="line" v-if="message || !data">
      {{ message || '正在载入助手…'
      }}<button v-if="!busy && message !== '已保存'" @click="data ? discard() : reload()">重新加载</button>
    </div>
  </section>
</template>
<style scoped>
.bot {
  color: var(--text);
  max-width: 760px;
  margin: auto;
  overflow-wrap: anywhere;
}
header,
.line,
.choices,
.bot .toggle,
.choices label,
nav {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-direction: row;
}
header,
.choices {
  flex-wrap: wrap;
}
header {
  padding: 10px 0 22px;
  border-bottom: 1px solid var(--line);
  margin-bottom: 22px;
  gap: 16px;
}
.face,
.face img {
  height: 54px;
  width: 54px;
  border-radius: 50%;
  background: var(--bg-tint);
  font-size: 26px;
  display: grid;
  place-items: center;
  overflow: hidden;
}
.identity {
  flex: 1;
  min-width: 135px;
}
.identity h2 {
  font-size: 20px;
}
nav {
  background: var(--bg-tint);
  border-radius: 12px;
  padding: 4px;
  gap: 3px;
}
nav button {
  background: transparent;
  border: none;
  color: var(--muted);
  flex: 1;
}
nav button[aria-pressed='true'] {
  background: var(--surface);
  color: var(--text);
  box-shadow: 0 2px 6px #14284912;
}
.stack,
.pair {
  display: grid;
  gap: 16px;
}
.pair {
  grid-template-columns: minmax(0, 1fr) minmax(0, 2fr);
}
.stack > button {
  justify-self: start;
}
small {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.7;
}
.line > * {
  flex-shrink: 0;
}
.line input {
  min-width: 0;
  flex: 1;
}
.line small {
  flex-shrink: 1;
}
.actions,
[role='status'] {
  margin-top: 18px;
}
select {
  font: inherit;
  background: var(--bg);
  color: var(--text);
  border: 1px solid var(--field-line);
  padding: 10px;
  border-radius: 10px;
}
.thread {
  max-height: 365px;
  overflow: auto;
}
article,
.reply {
  background: var(--bg-tint);
  border-radius: 14px;
  padding: 14px 18px;
  margin-bottom: 10px;
  white-space: pre-wrap;
  font-size: 14px;
  line-height: 1.7;
}
article button {
  padding: 4px 9px;
  font-size: 12px;
}
h3 {
  font-size: 16px;
  margin: 10px 0 0;
}
@media (max-width: 580px) {
  nav {
    width: 100%;
  }
  .pair {
    grid-template-columns: minmax(0, 1fr);
  }
  .line button {
    padding: 8px 10px;
  }
  .bot .stack {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
