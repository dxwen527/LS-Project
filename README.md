# 隆深采购订单助手

这是一个用于根据客户采购订单 PDF 生成供应商采购合同/订单的业务工具。系统支持上传客户订单 PDF，自动识别订单编号、日期、客户信息、产品明细、金额和备注，人工确认后生成可下载、可再次编辑盖章的 Word 文件。

## 技术栈

- 后端：Python 3 + FastAPI + Uvicorn
- 前端：Vue 3 + Vite + TypeScript
- 文档生成：python-docx
- PDF 解析：pdfplumber、pypdfium2、rapidocr-onnxruntime
- 数据存储：SQLite，默认路径 `app_data/orders.sqlite3`

## 已完成模块

- 合同管理：上传客户采购订单 PDF，解析订单字段并生成供应商采购订单
- 历史订单：保存生成记录，支持编辑盖章和下载已生成的 Word 文件
- PDF/OCR 解析：支持文字型 PDF，并保留扫描件 OCR 识别能力
- 对账管理：已预留菜单和空窗口，后续可扩展对账单导入、差异核对和结算跟进
- 前端布局：左侧业务菜单、合同工作台、移动端自适应导航

## 目录结构

```text
.
├── app.py                         # FastAPI 启动入口
├── backend/app/
│   ├── main.py                    # FastAPI 应用、路由注册和前端托管
│   ├── core/paths.py              # 项目路径、上传/生成目录配置
│   ├── features/contracts/        # 合同管理：解析、生成、存储和路由
│   ├── features/reconciliation/   # 对账管理：预留路由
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

首次启动前必须设置初始管理员密码。复制 `.env.example` 为 `.env` 后，修改 `INITIAL_ADMIN_PASSWORD`；正式 HTTPS 站点请把 `SESSION_COOKIE_SECURE` 改为 `true`。

生产环境使用 Docker 启动：

```bash
docker compose up -d --build
```

服务默认运行在 `http://服务器地址:8000`。订单数据库、上传的 PDF 和生成的 Word 会持久化在宿主机的 `app_data/` 目录。

首次启动后使用账号 `admin` 和 `INITIAL_ADMIN_PASSWORD` 的值登录。账号管理中可创建其他用户、角色并分配菜单与操作权限。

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

- `GET /api/contracts/orders`：获取历史订单
- `POST /api/contracts/parse`：上传并解析客户订单 PDF，表单字段名为 `file`
- `POST /api/contracts/generate`：根据确认后的订单草稿生成 Word
- `GET /api/reconciliation/status`：获取对账管理预留模块状态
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

- `app_data/uploads/`：上传的客户订单 PDF
- `app_data/generated/`：生成的 Word 文件
- `app_data/orders.sqlite3`：历史订单数据库

这些文件属于本地运行数据，可以按需备份或清理。
