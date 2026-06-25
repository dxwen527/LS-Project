import { onBeforeUnmount, onMounted, ref } from 'vue';
import { accountsApi, type AccountUser } from '../api/accounts';

export function useAuth() {
  const user = ref<AccountUser | null>(null);
  const checking = ref(true);

  function setUser(currentUser: AccountUser): void {
    user.value = currentUser;
  }

  async function logout(): Promise<void> {
    await accountsApi.logout().catch(() => undefined);
    user.value = null;
  }

  function expire(): void {
    user.value = null;
  }

  onMounted(async () => {
    window.addEventListener('auth-expired', expire);
    try {
      user.value = (await accountsApi.me()).user;
    } catch {
      user.value = null;
    } finally {
      checking.value = false;
    }
  });

  onBeforeUnmount(() => window.removeEventListener('auth-expired', expire));

  return { user, checking, setUser, logout };
}
