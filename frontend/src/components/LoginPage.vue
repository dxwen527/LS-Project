<template>
  <main class="login-page">
    <section class="login-panel">
      <div class="login-brand"><span>LS</span><div><strong>隆深业务管理系统</strong><small>Business Console</small></div></div>
      <div class="login-copy"><p class="eyebrow">账号登录</p><h1>欢迎回来</h1><p>登录后按角色权限进入业务模块。</p></div>
      <form @submit.prevent="submit">
        <label>账号<input v-model.trim="username" autocomplete="username" required /></label>
        <label>密码<input v-model="password" type="password" autocomplete="current-password" required /></label>
        <p v-if="error" class="form-error">{{ error }}</p>
        <button class="primary login-submit" type="submit" :disabled="loading">{{ loading ? '正在登录...' : '登录系统' }}</button>
      </form>
    </section>
  </main>
</template>

<script setup lang="ts">
import { ref } from 'vue';
import { accountsApi, type AccountUser } from '../api/accounts';

const emit = defineEmits<{ loggedIn: [user: AccountUser] }>();
const username = ref('admin');
const password = ref('');
const error = ref('');
const loading = ref(false);

async function submit(): Promise<void> {
  loading.value = true;
  error.value = '';
  try {
    emit('loggedIn', (await accountsApi.login(username.value, password.value)).user);
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : '登录失败';
  } finally {
    loading.value = false;
  }
}
</script>
