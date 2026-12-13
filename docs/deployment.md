# Faber 单机部署

这套配置适合个人或相互信任的小组。系统使用一个共享的浏览器和执行沙箱，不提供租户隔离；**不要开放匿名注册或把账号交给不受信任的人**。后端一次只部署一个实例，正在运行的任务不支持跨实例恢复。

## 服务器准备

- 准备一台可通过 SSH 登录的专用 Linux 主机、Docker Engine、Docker Compose（需支持 `up --wait`）和一个可用的域名。建议起步配置为 2 vCPU、4 GB 内存、30 GB 可用磁盘，并按浏览器任务负载调整。
- 公网只开放 TCP `80` / `443` 给网关。SSH 限制来源；可信小组场景建议再用 VPN、访问网关或来源 IP 限制访问。不要开放 Postgres、Redis、API 或沙箱端口。
- 让域名指向服务器。运行在云主机上时，在云平台侧禁用沙箱访问实例元数据的能力，不要给这台主机挂不必要的云权限，也不要把 Docker Socket 或宿主敏感目录挂载到服务容器。
- 使用工作区仓库和其中固定的三个子模块版本。当前 `.gitmodules` 使用 SSH URL；服务器需具备相应只读访问权限，或用 HTTPS 读取这些公开仓库。

## 配置并启动

从根仓库目录执行：

```sh
git submodule update --init --recursive
umask 077
cp .env.production.example .env.production
```

`.env.production` 中的 `AUTH_SECRET_KEY`、`POSTGRES_PASSWORD`、`REDIS_PASSWORD` 各用 `openssl rand -hex 32` 生成独立值。Hex 字符也能直接用于数据库连接地址，不需要做 URL 转义。这个文件不进 Git，不复制本地 `.env`、`config.yaml` 或已有数据库。

正式服务器设置 `FABER_SITE_ADDRESS` 为实际域名（不加协议），`FABER_BIND_IP` 为 `0.0.0.0`，保留默认 `80` / `443`。Caddy 负责 HTTPS，需要域名解析和端口均可从公网到达。默认 `127.0.0.1` 和 `:80` 只用于本机演练；不要用明文 HTTP 对公网开放。

```sh
docker compose --env-file .env.production -f compose.production.yml config --quiet
docker compose --env-file .env.production -f compose.production.yml up -d --build --wait --wait-timeout 180
docker compose --env-file .env.production -f compose.production.yml ps
```

不要直接输出展开后的 `compose config`，其中包含密钥。也不要在已有生产库上改 `POSTGRES_PASSWORD` 后直接重启：数据库初次初始化后，必须在库内同步轮换密码。

## 创建账号和模型配置

公开注册默认关闭。通过服务器终端创建账号，密码在终端交互输入：

```sh
docker compose --env-file .env.production -f compose.production.yml exec api \
  python /app/scripts/create_user.py operator@example.com --name Operator
```

用 Chrome 登录，进入 Faber 设置，填写自己的模型提供商地址、模型名和新密钥，测试通过再保存。部署版不从共享环境变量继承模型密钥。配置保存在该用户的数据库记录中，读接口不会回传密钥，请按敏感信息管理数据库备份。部署版默认仅允许远程 HTTP / SSE MCP 服务，不在 API 容器中启动本地 MCP 命令。

浏览器验证：发送一条不调用工具的短任务，检查计划、进度、最终回复及刷新后历史；再检查附件上传下载、浏览器截图和远程桌面。`GET /api/status` 的业务 `code` 应为 `200`，且所有健康项正常。

## 数据、更新和回滚

- `postgres_data` 持久化会话、消息、事件和文件元数据；`api_data` 持久化文件正文和运行配置；`redis_data` 持久化 Redis 缓存；`caddy_data` 和 `caddy_config` 持久化证书与配置。任务在 API 进程内运行，重启后只保留已落库的进度，不会重新执行任务。沙箱的临时工作目录不做持久化。
- 更新前保留数据库逻辑备份与 `api_data` 的一致快照；先暂停写入，验证备份可用，再更新已固定的主仓库和子模块版本。API 启动会自动运行 Alembic 迁移。
- 回滚先恢复上一版代码和对应子模块；如果已经执行了不兼容的数据库迁移，需恢复相配套的数据备份，不能只换镜像。不要使用 `down -v` 停止生产实例。
- 排查可用 `docker compose --env-file .env.production -f compose.production.yml logs --tail=100 api gateway sandbox`。日志和备份不要公开分享。

## 本机验收说明

保持回环绑定，可将 `FABER_HTTP_PORT` 和 `FABER_HTTPS_PORT` 改为 `8300` 和 `8443`，并用 `-p faber-deploy-check` 使用单独的容器和数据卷。`scripts/fixtures/smoke_model.py` 是可选的 OpenAI 兼容测试模型，只用于验收环境。`FABER_BROWSER_SMOKE` 让沙箱打开内联测试页；追加 `FABER_RECONNECT_SMOKE` 可以留出刷新时间。无进度超时设为小于 15 秒时，`FABER_TIMEOUT_SMOKE` 会触发超时。`FABER_WAIT_SMOKE` 会先提问，回复「确认继续」后跑完。正式服务不要启用它。
