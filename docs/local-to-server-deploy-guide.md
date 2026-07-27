# 本地修改后更新服务器操作指南

这份文档用于说明：当你已经在本地电脑完成代码修改，并确认功能可用后，如何通过 Git 把新版本更新到服务器。

项目的更新链路是：

```text
本地修改代码
-> 本地验证
-> Git 提交
-> 推送到远程仓库
-> 登录服务器
-> 服务器拉取最新代码
-> Docker 重新构建并启动
```

## 1. 本地开发和验证

进入本地项目目录：

```bash
cd /Users/1924167890qq.com/Documents/LS_Project
```

查看当前改动：

```bash
git status
```

如果这次修改涉及后端，运行后端测试：

```bash
.venv/bin/python -m unittest tests.test_accounts tests.test_fastapi_app tests.test_server_static tests.test_storage
```

如果这次修改涉及前端，运行前端构建：

```bash
cd frontend
npm run build
cd ..
```

如果修改了 `Dockerfile`、`docker-compose.yml` 或部署配置，检查 Docker Compose 配置：

```bash
docker compose config
```

确认没有报错后，再继续提交代码。

## 2. 本地提交代码

查看改动文件：

```bash
git status
```

把本次要上线的代码加入提交：

```bash
git add .
```

提交一个版本：

```bash
git commit -m "这里写本次修改说明"
```

示例：

```bash
git commit -m "完善BOM物料明细管理"
```

推送到远程仓库：

```bash
git push
```

如果这是第一次配置远程仓库，需要先绑定远程地址：

```bash
git remote add origin 你的仓库地址
git push -u origin main
```

以后正常更新时，只需要执行：

```bash
git push
```

## 3. 登录服务器

在本地终端登录服务器：

```bash
ssh 用户名@服务器IP
```

示例：

```bash
ssh root@你的服务器IP
```

登录成功后，进入服务器上的项目目录：

```bash
cd /你的服务器项目目录/LS_Project
```

如果不确定项目目录在哪里，可以在服务器上查找或查看之前部署记录。

## 4. 服务器拉取最新代码

在服务器项目目录执行：

```bash
git pull
```

这一步会把你本地刚刚 `git push` 的代码同步到服务器。

正常情况下，服务器只负责运行项目，不直接修改代码，所以 `git pull` 应该可以顺利完成。

如果 `git pull` 提示冲突，不要随便执行 `git reset --hard`，因为可能会覆盖服务器上的文件。先看清楚提示，必要时再处理。

## 5. 服务器重新构建并启动

在服务器项目目录执行：

```bash
docker compose up -d --build
```

这个命令会自动完成：

```text
重新构建前端
重新打包后端镜像
停止旧容器
启动新容器
保留 app_data/ 里的业务数据和生成文件
```

启动后查看最近日志：

```bash
docker compose logs --tail=100 purchase-order-app
```

如果日志没有明显报错，就可以访问系统：

```text
http://服务器IP:8000
```

如果已经配置域名，就访问你的正式域名。

## 6. 每次上线最常用命令

本地电脑执行：

```bash
cd /Users/1924167890qq.com/Documents/LS_Project
git status
git add .
git commit -m "本次修改说明"
git push
```

服务器执行：

```bash
cd /你的服务器项目目录/LS_Project
git pull
docker compose up -d --build
docker compose logs --tail=100 purchase-order-app
```

## 7. 重要注意事项

`app_data/` 是运行数据目录，里面可能包含生成的 Word 文件、附件和本地数据库文件。服务器上的 `app_data/` 不要删除。

`.env` 是服务器环境配置，里面可能包含数据库密码、初始管理员密码等敏感信息。通常不要提交到 Git，也不要用本地 `.env` 覆盖服务器 `.env`。

代码通过 Git 更新，业务数据通过服务器上的数据库和 `app_data/` 保留。上线时更新的是程序版本，不是清空业务数据。

生产环境首次启动需要设置 `INITIAL_ADMIN_PASSWORD`。管理员账号已经初始化后，后续启动通常不再依赖这个值。

如果正式站点使用 HTTPS，应在服务器 `.env` 中设置：

```env
SESSION_COOKIE_SECURE=true
```

## 8. 常见问题

### git push 报错

可能原因：

- 本地还没有绑定远程仓库
- 当前分支和远程分支没有关联
- 远程仓库需要登录或权限

可以先查看远程仓库配置：

```bash
git remote -v
```

### git pull 报冲突

说明服务器上的代码和远程仓库代码不一致。

建议先查看状态：

```bash
git status
```

如果服务器上有人手动改过代码，要先确认这些改动是否需要保留。不要直接删除或强制覆盖。

### docker compose up 后网站打不开

先看容器状态：

```bash
docker compose ps
```

再看日志：

```bash
docker compose logs --tail=100 purchase-order-app
```

常见原因包括：

- `.env` 配置不正确
- MySQL 地址、账号或密码不正确
- 服务器端口没有开放
- Docker 构建过程中依赖下载失败

### 前端页面还是旧版本

可以尝试：

```bash
docker compose up -d --build
```

然后浏览器强制刷新页面。

如果仍然是旧版本，确认服务器上的代码是否已经更新：

```bash
git log --oneline -5
```

## 9. 可选：以后做一键部署脚本

后续可以增加一个服务器部署脚本，例如 `deploy.sh`：

```bash
#!/usr/bin/env bash
set -e

git pull
docker compose up -d --build
docker compose logs --tail=100 purchase-order-app
```

以后服务器上只需要执行：

```bash
./deploy.sh
```

这样可以减少重复输入命令的麻烦。
