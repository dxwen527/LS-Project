# Element Plus Frontend Refactor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the Vue frontend around Element Plus with a standard operations-console shell and an order-workbench contract flow.

**Architecture:** Keep the existing backend APIs and permission model. Replace hand-written controls with Element Plus, split large pages into layouts, views, composables, and feature components, and preserve current module-switching behavior without adding Vue Router.

**Tech Stack:** Vue 3, Vite, TypeScript, Element Plus, @element-plus/icons-vue.

---

### Task 1: Dependencies And Element Setup

**Files:**
- Modify: `frontend/package.json`
- Modify: `frontend/src/main.ts`
- Create: `frontend/src/styles/element-theme.css`
- Create: `frontend/src/styles/app.css`

- [ ] Install `element-plus` and `@element-plus/icons-vue`.
- [ ] Import Element Plus CSS and local theme files in `main.ts`.
- [ ] Register Element Plus and icons globally.
- [ ] Run `npm run build` and resolve import/type errors.

### Task 2: App Shell And Auth State

**Files:**
- Create: `frontend/src/composables/useAuth.ts`
- Create: `frontend/src/composables/usePermissions.ts`
- Create: `frontend/src/layouts/AppShell.vue`
- Create: `frontend/src/layouts/AuthLayout.vue`
- Modify: `frontend/src/App.vue`

- [ ] Move login/session state and permission helpers out of `App.vue`.
- [ ] Build Element Plus shell using `el-container`, `el-aside`, `el-header`, `el-menu`, `el-dropdown`, and `el-main`.
- [ ] Preserve existing module selection behavior and permission visibility.
- [ ] Run `npm run build`.

### Task 3: Contract Workbench

**Files:**
- Create: `frontend/src/composables/useOrderDraft.ts`
- Create: `frontend/src/views/contracts/NewContractView.vue`
- Create: `frontend/src/views/contracts/HistoryOrdersView.vue`
- Create: `frontend/src/components/contracts/LineItemsEditor.vue`
- Create: `frontend/src/components/contracts/FixedParties.vue`
- Modify: `frontend/src/components/ContractLayout.vue`

- [ ] Move new-contract logic into a composable.
- [ ] Replace form, table, date inputs, messages, and actions with Element Plus components.
- [ ] Replace history list, pagination, and edit dialog with Element Plus components.
- [ ] Keep generated draft JSON fields and API payloads unchanged.
- [ ] Run `npm run build`.

### Task 4: Account And Permission Views

**Files:**
- Create: `frontend/src/views/accounts/UserManagementView.vue`
- Create: `frontend/src/views/accounts/RoleManagementView.vue`
- Create: `frontend/src/views/accounts/PermissionManagementView.vue`
- Modify: `frontend/src/components/AccountLayout.vue`

- [ ] Replace user/role tables and dialogs with Element Plus.
- [ ] Replace permission role picker and checkbox groups with Element Plus.
- [ ] Preserve account API calls, validation requirements, and visible error messages.
- [ ] Run `npm run build`.

### Task 5: Styling Cleanup And Verification

**Files:**
- Modify: `frontend/src/styles.css`
- Modify: `frontend/src/styles/app.css`
- Modify: `frontend/src/styles/element-theme.css`

- [ ] Remove obsolete global CSS that styled old native controls.
- [ ] Keep only layout, typography, workbench, and document-preview styles that Element Plus does not provide.
- [ ] Run backend tests: `.venv/bin/python -m unittest tests.test_fastapi_app tests.test_server_static tests.test_storage tests.test_accounts`.
- [ ] Run frontend build: `cd frontend && npm run build`.
- [ ] Start the frontend if useful and visually check login, new contract, history editor, and account pages.
