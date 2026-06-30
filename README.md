# 隆深采购订单助手

这是一个用于手工录入加工单明细并生成供应商采购 Word 的业务工具。系统支持填写订单编号、客户、尺寸、型号、类型、数量、交期、产品明细、金额和备注，确认后生成可下载、可再次编辑盖章的 Word 文件，并提供供应商资料、BOM 和附件管理。

## 技术栈

- 后端：Python 3 + FastAPI + Uvicorn
- 前端：Vue 3 + Vite + TypeScript
- 文档生成：python-docx
- 数据存储：SQLite，默认路径 `app_data/orders.sqlite3`

## 已完成模块

- 合同管理：手工录入加工单基础信息和加工明细，并生成供应商采购 Word
- 历史加工单：保存生成记录，支持按权限查看客户和金额，编辑盖章、下载 Word、上传 BOM 和管理附件
- 采购管理：在供应商管理子页面维护供应商公司名、联系人、联系电话、地址、税号、公司账户号码和开户行
- 前端布局：左侧业务菜单、加工单工作台、移动端自适应导航

## 目录结构

```text
.
├── app.py                         # FastAPI 启动入口
├── backend/app/
│   ├── main.py                    # FastAPI 应用、路由注册和前端托管
│   ├── core/paths.py              # 项目路径、生成目录配置
│   ├── features/contracts/        # 合同管理：生成、存储和路由
│   ├── features/reconciliation/   # 采购管理：供应商资料路由和存储
│   └── shared/files.py            # 文件名清洗、静态资源解析等通用工具
├── frontend/
│   ├── src/                       # Vue 前端源码
│   └── dist/                      # 前端构建产物，后端会直接托管
├── tests/                         # 后端单元测试
├── requirements.txt               # Python 依赖
└── 订单LC043011SBI1_150PCS_0616.docx # Word 生成模板
```

## 环境准备

建议在项目根目录创建虚拟环境：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Docker 部署

新数据库首次启动前需要设置初始管理员密码，用于创建 `admin` 账号。数据库里已经存在 `admin` 后，后续启动会直接使用数据库中的账号密码，不再要求设置 `INITIAL_ADMIN_PASSWORD`。正式 HTTPS 站点请把 `SESSION_COOKIE_SECURE` 改为 `true`。

生产环境使用 Docker 启动：

```bash
docker compose up -d --build
```

服务默认运行在 `http://服务器地址:8000`。订单数据库和生成的 Word 会持久化在宿主机的 `app_data/` 目录。

首次启动后使用账号 `admin` 和首次设置的 `INITIAL_ADMIN_PASSWORD` 值登录。账号管理中可创建其他用户、角色并分配菜单与操作权限。

## 构建前端

后端一体运行时会托管 `frontend/dist`，因此首次运行或修改前端后需要构建：

```bash
cd frontend
npm install
npm run build
cd ..
```

## 启动项目

在项目根目录执行：

```bash
.venv/bin/python app.py --host 127.0.0.1 --port 8001
```

访问地址：

```text
http://127.0.0.1:8001/
```

如果端口 `8001` 被占用，可以换成其他端口：

```bash
.venv/bin/python app.py --host 127.0.0.1 --port 8002
```

## 前后端分开开发

启动后端：

```bash
.venv/bin/python app.py --host 127.0.0.1 --port 8001
```

启动前端开发服务器：

```bash
cd frontend
npm run dev
```

前端地址：

```text
http://127.0.0.1:5173/
```

Vite 已配置代理，会把 `/api` 和 `/downloads` 转发到 `http://127.0.0.1:8001`。

## 常用接口

- `GET /api/contracts/orders`：获取历史加工单
- `POST /api/contracts/generate`：根据手工录入的加工单草稿生成 Word
- `GET /api/contracts/orders/{order_id}/attachments?kind=bom|file`：获取加工单 BOM 或附件列表
- `POST /api/contracts/orders/{order_id}/attachments`：上传加工单 BOM 或附件
- `DELETE /api/contracts/orders/{order_id}/attachments/{attachment_id}`：删除加工单附件
- `GET /api/reconciliation/suppliers`：获取供应商列表
- `POST /api/reconciliation/suppliers`：新增供应商
- `PATCH /api/reconciliation/suppliers/{supplier_id}`：编辑供应商
- `DELETE /api/reconciliation/suppliers/{supplier_id}`：删除供应商
- `GET /downloads/{filename}`：下载生成文件

## 运行测试

后端测试：

```bash
.venv/bin/python -m unittest discover -s tests
```

前端类型检查和构建：

```bash
cd frontend
npm run build
```

## 数据和生成文件

运行过程中会自动创建 `app_data/` 目录：

- `app_data/generated/`：生成的 Word 文件
- `app_data/attachments/`：BOM 和加工单附件
- `app_data/orders.sqlite3`：历史加工单数据库
- `app_data/suppliers.sqlite3`：供应商数据库

这些文件属于本地运行数据，可以按需备份或清理。
