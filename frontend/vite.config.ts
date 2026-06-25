import { defineConfig } from 'vite';
import vue from '@vitejs/plugin-vue';

export default defineConfig({
  plugins: [vue()],
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          vue: ['vue'],
          element: ['element-plus', '@element-plus/icons-vue']
        }
      }
    }
  },
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8001',
      '/downloads': 'http://127.0.0.1:8001'
    }
  }
});
