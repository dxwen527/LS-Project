# 隆深采购订单助手协作指南

## 项目目标

这是一个面向隆深采购订单的业务应用：上传客户订单 PDF，识别订单信息，人工确认后生成供应商采购订单 Word，并在历史订单中再次编辑、盖采购方印章和保存 Word。

本项目以**可部署性优先**。功能不能依赖开发者个人电脑上的 Office、文件路径或临时手工操作；生产环境必须能通过版本化配置和容器镜像完整复现。

## 技术与入口

- 后端：Python、FastAPI、Uvicorn，入口为 `app.py`。
- 前端：Vue 3、Vite、TypeScript，源码位于 `frontend/src/`。
- 文档：`python-docx` 生成 Word。
- 数据：SQLite 和生成文件位于 `app_data/`，属于运行数据，不应提交或在代码修改中删除。
- 账号：`app_data/accounts.sqlite3` 保存用户、角色、权限和会话。首个管理员固定为 `admin`，密码只能由 `INITIAL_ADMIN_PASSWORD` 初始化；生产环境必须设置该变量，HTTPS 站点必须设置 `SESSION_COOKIE_SECURE=true`。
- 原始 Word 模板：`订单LC043011SBI1_150PCS_0616.docx`。除非用户明确要求，不得改动模板。

## 业务规则

- 采购方和供货方信息固定在 `backend/app/features/contracts/models.py` 的常量中，前端不能修改，后端也必须忽略客户端提交的公司信息。
- 正式 Word 文件名必须使用上传 PDF 的文件名 stem；仅在没有来源 PDF 时才可以回退为订单编号。
- 新建合同页负责上传、解析、编辑、Word 预览和确认生成；不显示历史订单。
- 用户确认生成后，必须保存订单记录及完整 `draft_json`，再跳转到历史订单管理页。
- 历史订单可编辑产品、备注、说明和签章日期。缺少完整草稿的旧记录必须标记为不可编辑，不得伪造明细。
- 采购方盖章仅插入采购方签章区域。当前默认章是 `backend/app/assets/mock_buyer_stamp.png`；以后用户提供真实图片时替换该文件，不增加每单上传印章的流程。
- 订单预览和最终 Word 都要包含说明、签章区域、签章日期与隆深地址。页面底部只展示隆深地址。
- 编辑后覆盖原 Word，不维护历史版本，除非用户以后提出版本管理需求。

## 部署

- 生产环境使用 `Dockerfile` 与 `docker-compose.yml`。
- 部署命令：`docker compose up -d --build`。
- 服务器必须将宿主机 `app_data/` 挂载到容器 `/app/app_data`，以保留 SQLite、上传 PDF 和 Word 文件。
- 服务器构建镜像时需要能访问镜像仓库与 Python 包源；运行时不依赖用户电脑上的 Office 软件。

## 修改约束

- 先阅读相关路由、模型、存储和前端组件，遵循现有的 FastAPI 与 Vue 写法，避免不相关的重构。
- 保留用户已有的工作区改动；不要使用破坏性 Git 命令，也不要清理 `app_data/`，除非用户明确要求清理生成文件。
- 修改 Word 生成逻辑时，保持模板表格、说明、签章和页脚布局可读；增加或调整印章后应检查生成文档的实际版式。
- 新增接口时同步更新前端 API 类型、路由测试和用户可见错误信息。
- 新增业务菜单或高风险操作时，同步补入账号权限目录，并在前端导航和后端接口两端实施权限校验。
- 下载接口只能提供 `app_data/generated/` 内经过文件名清洗的文件。

## 验证要求

后端变更后运行：

```bash
python3 -m unittest tests.test_fastapi_app tests.test_generator tests.test_parser tests.test_server_static tests.test_storage
```

前端变更后运行：

```bash
cd frontend
npm run build
```

涉及部署时，还应验证：

```bash
docker compose config
docker compose up -d --build
docker compose logs --tail=100 purchase-order-app
```
