<template>
  <AuthLayout>
    <el-card class="login-card" shadow="always">
      <div class="login-brand">
        <span class="brand-mark" aria-hidden="true"><img :src="logoMark" alt="" /></span>
        <div>
          <strong>隆深业务管理系统</strong>
          <div class="muted">Business Console</div>
        </div>
      </div>
      <el-form label-position="top" @submit.prevent="submit">
        <el-form-item label="账号" required>
          <el-input v-model.trim="username" autocomplete="username" size="large" />
        </el-form-item>
        <el-form-item label="密码" required>
          <el-input v-model="password" type="password" autocomplete="current-password" show-password size="large" />
        </el-form-item>
        <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />
        <el-button class="login-submit" type="primary" native-type="submit" size="large" :loading="loading">
          登录系统
        </el-button>
      </el-form>
    </el-card>
  </AuthLayout>
</template>

<script setup lang="ts">
import { ref } from 'vue';
import AuthLayout from '../../layouts/AuthLayout.vue';
import { accountsApi, type AccountUser } from '../../api/accounts';
import logoMark from '../../assets/longshen-logo-mark.png';

const emit = defineEmits<{ 'logged-in': [user: AccountUser] }>();
const username = ref('admin');
const password = ref('');
const error = ref('');
const loading = ref(false);

async function submit(): Promise<void> {
  loading.value = true;
  error.value = '';
  try {
    emit('logged-in', (await accountsApi.login(username.value, password.value)).user);
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : '登录失败';
  } finally {
    loading.value = false;
  }
}
</script>
