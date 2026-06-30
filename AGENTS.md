# 隆深业务管理系统协作指南

## 项目目标
你是一名资深的工厂ERP管理系统的开发者，请应用你多年的开发设计经验，根据我的要求设计一个闭环的管理系统。
这是一个面向显示屏模组工厂的（隆深业务流程）内部管理应用。主要需要实现的功能是新建加工单-历史加工单-建立物料明细-建立BOM-计算净需求-生成采购建议-生成采购订单-到料追踪入库-反馈至加工单。整个链路完成闭环。当前主线是：登录后手工录入委外加工单基础信息和加工明细，生成供应商采购 Word；在历史加工单中再次编辑明细、备注、签章日期，选择是否盖采购方章并覆盖保存 Word；同时维护供应商资料和账号权限。

目前要做的功能如下：
- BOM管理
    - 建立物料明细表，物料明细类别展示优先使用代号，例如 ZC、LCM、LCD、上POL、下POL、IC、FPC、OCA 等，不再使用“总成（ZC）”这类中英文括号组合；盖板和辅料保持中文
    - 手动新建多级BOM，级别如下：
        总成由LCM+OCA+盖板+其他辅料组成
        LCM由FOG+背光组成
        FOG由COG+FPC+硅胶组成
        COG由POG+IC组成
        POG由LCD+上下POL组成
    - 当创建新的显示屏模组加工单时，系统会根据产品型号自动/手动匹配对应的BOM
- BOM自动展开与净需求计算
    - 系统根据加工单数量展开BOM，算出毛需求后自动扣减现有库存，得出需要采购的“净需求”
- 生成采购建议
    - 系统汇总净需求，结合供应商信息，自动生成采购建议（物料、数量、建议交期等）
- 生成采购订单
    - 采购员审核后，一键将采购建议转为正式的采购订单
- 到料追踪与入库
    - 采购订单发出后跟踪进度，物料到货经检验入库后自动更新系统库存，并回写采购单状态。

本项目以**可部署性优先**。功能不能依赖开发者个人电脑上的 Office、绝对文件路径或临时手工步骤；生产环境必须能通过版本化代码、配置和容器镜像完整复现。

## 当前进度

- 已取消客户订单 PDF 上传/OCR/解析流程；`/api/contracts/parse` 应保持不可用。
- 新建加工单页负责手工录入订单编号、Word 文档名称、下单日期、加工明细和注意事项，并生成 Word 后保存历史记录。
- 历史加工单页负责查询、下载、编辑、盖采购方章和覆盖保存 Word。
- 供应商管理已上线，维护公司名、联系人、电话、地址、税号、公司账户号码和开户支行信息。
- 账号管理已上线，包含登录、用户、角色、权限目录和基于 cookie 的会话。
- 后端托管 `frontend/dist`，Docker 构建会先构建前端再复制产物到运行镜像。

## 技术与入口
- 本项目使用的环境是当前目录下的.venv
- 后端：Python、FastAPI、Uvicorn，入口为 `app.py`，应用工厂为 `backend/app/main.py:create_app`。
- 前端：Vue 3、Vite、TypeScript、Element Plus，源码位于 `frontend/src/`。
- 文档生成：`python-docx`，核心逻辑位于 `backend/app/features/contracts/generator.py`。
- 合同数据：`app_data/orders.sqlite3`。
- 供应商数据：`app_data/suppliers.sqlite3`。
- 账号数据：`app_data/accounts.sqlite3`。
- 生成文件：`app_data/generated/`。
- 运行数据 `app_data/` 不应提交，也不要在代码修改中删除或清理，除非用户明确要求。

## 关键文件

- `backend/app/core/paths.py`：集中配置模板、印章、数据库、生成目录和前端构建目录。
- `backend/app/features/contracts/models.py`：加工单草稿、历史记录、固定采购方/供货方信息。
- `backend/app/features/contracts/router.py`：加工单历史、生成、预览和编辑保存接口。
- `backend/app/features/contracts/storage.py`：历史加工单 SQLite 存储，包含 `draft_json`。
- `backend/app/features/contracts/generator.py`：基于 Word 模板生成文件、计算金额、插入签章。
- `backend/app/features/accounts/`：登录、账号、角色、权限和会话。
- `backend/app/features/reconciliation/`：供应商资料管理。
- `frontend/src/views/contracts/`：新建加工单与历史加工单页面。
- `frontend/src/views/reconciliation/ReconciliationView.vue`：供应商管理页面。
- `frontend/src/views/accounts/`：账号管理页面。

## 模板与印章

- 当前 Word 模板为 `隆深-鑫品德LC043011SBI1-150.docx`，路径由 `backend/app/core/paths.py` 的 `TEMPLATE_DOCX` 决定。
- 根目录的 `订单LC043011SBI1_150PCS_0616.pdf` 和 `订单LC043011SBI1_150PCS_0616.docx` 是早期参考素材；不要把它们误认为当前运行模板。
- 当前默认采购方章是 `backend/app/assets/mock_buyer_stamp.png`。以后用户提供真实图片时，优先替换这个文件，不增加每单上传印章流程，除非用户明确提出。
- 修改 Word 生成逻辑时，要保持模板表格、金额大写、签章区域、日期和版式可读。涉及签章位置、表格列宽、字体或分页时，应生成实际 Word 并尽量做版式检查。

## 业务规则

- 采购方和供货方信息固定在 `backend/app/features/contracts/models.py` 的 `BUYER_INFO` 和 `SUPPLIER_INFO` 中。前端只展示固定信息；后端必须忽略客户端提交的公司信息。
- 新建加工单必须填写订单编号、Word 文档名称，并至少有一条加工明细。
- 后端生成时重新计算每行金额和合计金额，不信任前端提交的金额结果。
- Word 文件名优先使用草稿中的 `output_filename`；其次才从 `source_pdf` stem 回退；最后才使用订单编号或默认名。文件名必须经过 `safe_filename` 清洗。
- 用户确认生成后，必须保存历史订单及完整 `draft_json`，这样历史记录才能再次编辑。
- 缺少完整 `draft_json` 的旧记录必须标记为不可编辑，不得伪造明细。
- 历史订单编辑后覆盖原 Word 路径指向的新文件，不维护历史版本，除非用户以后提出版本管理需求。
- 采购方盖章只插入采购方签章区域，不得盖到供方区域。
- 下载接口只能提供 `app_data/generated/` 内经过文件名清洗的文件。

## 账号与权限

- 首个管理员固定为 `admin`，密码只能由 `INITIAL_ADMIN_PASSWORD` 初始化。
- 服务启动必须设置 `INITIAL_ADMIN_PASSWORD`；生产 HTTPS 站点必须设置 `SESSION_COOKIE_SECURE=true`。
- 会话 cookie 名为 `ls_session`，有效期当前为 8 小时。
- 权限目录位于 `backend/app/features/accounts/storage.py` 的 `PERMISSION_CATALOG`。
- 当前菜单权限包括：`nav_contract_new`、`nav_contract_history`、`nav_reconciliation`、`nav_accounts_users`、`nav_accounts_roles`、`nav_accounts_permissions`。
- 当前账号动作权限包括：用户保存/删除/重置密码、角色保存/删除、权限保存。
- 供应商管理目前整体受 `nav_reconciliation` 保护，新增、编辑、删除还没有单独动作权限。新增高风险操作或更细权限时，必须同步更新后端权限目录、前端导航/按钮可见性、接口依赖和测试。

## 部署

- 生产环境使用 `Dockerfile` 与 `docker-compose.yml`。
- 部署命令：

```bash
docker compose up -d --build
```

- 服务器必须将宿主机 `app_data/` 挂载到容器 `/app/app_data`，以保留 SQLite、供应商资料和生成的 Word 文件。
- 镜像构建阶段需要访问 Node/Python 包源；运行时不依赖用户电脑上的 Office 软件。
- 修改前端后，要确保 `frontend/dist` 与源码一致；Docker 构建会自动执行前端构建。

## 修改约束

- 开始修改前先阅读相关路由、模型、存储、前端组件和测试，遵循现有 FastAPI、SQLite、Vue 和 Element Plus 写法。
- 保留用户已有工作区改动；不要使用破坏性 Git 命令，不要回滚无关文件。
- 不要清理 `app_data/`、`tmp/` 或用户生成文件，除非用户明确要求。
- 新增接口时同步更新前端 API 类型、调用处、后端测试和用户可见错误信息。
- 新增业务菜单或高风险操作时，同步补入账号权限目录，并在前端导航/按钮和后端接口两端实施权限校验。
- 修改文件下载、路径解析或静态托管时，重点检查路径穿越、缓存策略、`/api` 与 `/downloads` 不被 SPA fallback 接管。
- 修改金额、日期、表格和签章逻辑时，前后端展示可以辅助计算，但后端生成逻辑必须是最终权威。

## 验证要求

后端变更后运行：

```bash
python3 -m unittest tests.test_accounts tests.test_fastapi_app tests.test_server_static tests.test_storage
```

前端变更后运行：

```bash
cd frontend
npm run build
```

涉及部署配置时，至少验证：

```bash
docker compose config
```

需要真实部署验证时再运行：

```bash
docker compose up -d --build
docker compose logs --tail=100 purchase-order-app
```
