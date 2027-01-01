<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { accountApi, signedIn, type AccountUser } from '../account'
import { refreshEmailCaptcha, sendEmailCode, verifyEmailCaptcha, type EmailCaptchaConfig } from '../email-captcha'

defineProps<{ settlement: boolean }>()
const emit = defineEmits<{ finish: [success: boolean] }>()
const register = ref(false), secondStep = ref(false)
const email = ref(''), password = ref(''), otp = ref(''), code = ref(''), name = ref('')
const busy = ref(false), sending = ref(false), error = ref(''), hint = ref(''), seconds = ref(0)
const first = ref<HTMLInputElement>()
const lifetime = new AbortController()
let timer: ReturnType<typeof setInterval> | undefined
onMounted(() => first.value?.focus())
onBeforeUnmount(() => { lifetime.abort(); clearInterval(timer) })

function switchMode(value: boolean) {
  if (value === register.value) return
  register.value = value
  secondStep.value = false
  password.value = otp.value = code.value = error.value = hint.value = ''
}

async function send() {
  if (sending.value || busy.value || seconds.value || !first.value?.reportValidity()) return
  sending.value = true
  error.value = hint.value = ''
  const target = email.value
  try {
    const config = await accountApi<{ registrationOpen: boolean; captcha: EmailCaptchaConfig }>('/config')
    if (!config.registrationOpen) throw new Error('暂未开放注册')
    lifetime.signal.throwIfAborted()
    const token = await verifyEmailCaptcha(config.captcha, lifetime.signal)
    const result = await sendEmailCode(target, 'register', token)
    if (lifetime.signal.aborted) return
    hint.value = '验证码已发送，请查收邮件。'
    seconds.value = result.resend_after
    timer = setInterval(() => { if (--seconds.value <= 0) clearInterval(timer) }, 1000)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '发送失败，请重试'
  } finally {
    sending.value = false
    refreshEmailCaptcha()
  }
}

async function submit() {
  if (busy.value || sending.value) return
  busy.value = true
  error.value = hint.value = ''
  try {
    const body = { email: email.value, password: password.value }
    const result = await accountApi<{ user: AccountUser; csrf: string }>(
      register.value ? '/register' : '/login', 'POST',
      register.value ? { ...body, code: code.value, name: name.value } : { ...body, otp: otp.value })
    signedIn(result)
    emit('finish', true)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '操作失败，请重试'
    if (!register.value && error.value === '请输入两步验证码或恢复码') secondStep.value = true
  } finally { busy.value = false }
}
</script>

<template>
  <div class="shade" @keydown.esc="!busy && !sending && emit('finish', false)">
    <form role="dialog" aria-modal="true" aria-labelledby="db-title" @submit.prevent="submit">
      <button class="close" aria-label="关闭" type="button" :disabled="busy" @click="emit('finish', false)">×</button>
      <h2 id="db-title">{{ settlement ? '本局成绩上榜' : '全站排行榜' }}</h2>
      <p>{{ settlement ? '登录或注册后自动提交本局成绩，保留个人最佳。' : '已有主站账号可直接登录，之后每局自动上榜。' }}</p>
      <fieldset :disabled="busy || sending">
        <div class="tabs">
          <button type="button" :aria-pressed="!register" @click="switchMode(false)">登录</button>
          <button type="button" :aria-pressed="register" @click="switchMode(true)">注册</button>
        </div>
        <label>邮箱<input ref="first" v-model.trim="email" type="email" required autocomplete="username"></label>
        <template v-if="register">
          <label>邮箱验证码<span><input v-model="code" required inputmode="numeric" pattern="[0-9]{6}" maxlength="6" autocomplete="one-time-code" placeholder="6 位数字">
            <button type="button" :disabled="seconds > 0" @click="send">{{ sending ? '验证中…' : seconds ? seconds + ' 秒后重发' : '发送验证码' }}</button></span></label>
          <label>昵称（可选）<input v-model.trim="name" maxlength="40" autocomplete="nickname"></label>
        </template>
        <label>密码<input v-model="password" type="password" :autocomplete="register ? 'new-password' : 'current-password'" :minlength="register ? 8 : 1" maxlength="128" :placeholder="register ? '至少 8 位' : ''" required></label>
        <label v-if="secondStep">两步验证码或恢复码<input v-model.trim="otp" required maxlength="80" autocomplete="one-time-code"></label>
        <label v-if="register" class="agree"><input type="checkbox" required>我已了解本站为账户功能保存邮箱、昵称、头像、收藏与浏览记录，可在账户设置中删除。昵称和成绩会展示在排行榜上。</label>
        <p v-if="error || hint" role="status" :class="{ error }">{{ error || hint }}</p>
        <button class="submit">{{ busy ? '请稍候…' : register ? '注册并登录' : settlement ? '登录并提交成绩' : '登录' }}</button>
      </fieldset>
    </form>
  </div>
</template>

<style scoped>
.shade { position:fixed; inset:0; background:#050c0fd9; display:grid; overflow:auto; padding: max(14px,env(safe-area-inset-top)) 14px max(14px,env(safe-area-inset-bottom)); color:#f2efe4; font:15px/1.45 'Microsoft YaHei',sans-serif; }
form { position:relative; margin:auto; width:min(100%,390px); padding:22px; background:linear-gradient(135deg,#22343a,#101d21 62%); border:1px solid #3a5058; border-top:4px solid #ff7a1f; box-shadow:0 16px 60px #0009; }
h2 { font:bold italic 26px/1.4 'Microsoft YaHei',sans-serif; margin:4px 0 }
p,.agree { margin:0; color:#bdcccc; font-size:13px }
fieldset,label { display:grid; gap:5px; min-width:0; border:0; margin:0; padding:0 }
fieldset { margin-top:16px; gap:12px }
button,input { font:inherit; color:inherit; border-radius:0; padding:9px 12px; min-height:42px }
button { background:#2b4149; border:0; font-weight:bold; cursor:pointer; white-space:nowrap }
button:disabled { opacity:.65 }
.close { position:absolute; top:6px; right:6px; font-size:24px; background:transparent }
.tabs,span { display:flex; gap:6px }
.tabs button { flex:1; transform:skewX(-8deg) }
[aria-pressed=true] { box-shadow:inset 0 -3px #5ff5dc; color:#5ff5dc }
input { background:#0d1618; border:1px solid #486069; font-size:16px; min-width:0; width:100% }
input:not([type=checkbox]):focus {
  outline:none; border-color:#577371; background:#101f22;
  box-shadow:inset 0 -2px #5ff5dc; caret-color:#5ff5dc;
}
button:focus-visible, .agree input:focus-visible { outline:2px solid #ffb347; outline-offset:2px }
.agree { display:flex; align-items:flex-start; gap:8px }
.agree input { width:18px; height:18px; min-height:18px; padding:0; flex:none; accent-color:#ff7a1f }
.error { color:#ff9984 }
.submit { background:#ff7a1f; color:#1d0d02; border-bottom:4px solid #a1430a; transform:skewX(-8deg); font-size:18px; min-height:50px }
.agree input:checked { background:#168477 }
@media (max-height:720px) {
  form { padding:14px 16px }
  fieldset { margin-top:10px; gap:7px }
  label { gap:2px }
  h2 { font-size:22px }
  .close { top:0 }
}
</style>
