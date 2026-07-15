# 部署指南

这份指南把 `teleoperation_dataset_website` 从"能在本地跑"变成"有公网地址、真实数据库、真实对象存储、可以让机器人和同事都连上"的状态。

## 先搞清楚要部署几块

仓库里有三个独立的东西，**部署方式完全不同**：

| 部分 | 是什么 | 部署到哪 |
|---|---|---|
| `backend/` | FastAPI 服务，需要长连接（WebSocket）、需要数据库 | 一台常驻的服务器/容器平台 |
| `frontend/` | Next.js 网页 | 静态/边缘托管平台（Vercel 这类） |
| `sdk/` | Python 库，装在**机器人控制机**上，不部署到云端 | 不需要部署，机器人本地 `pip install` |

另外还需要两个基础设施：**Postgres 数据库**和 **S3 兼容对象存储**（存视频/动作数据）。

推荐路径是"托管云服务"，10-20 分钟能上线，不用管服务器。如果你们要求数据不出境/不出内网，文末有"自托管"的替代方案。

---

## 推荐路径：Railway（后端+数据库）+ Vercel（前端）+ Cloudflare R2（存储）

选这个组合的原因：三家都有免费/低价档位，都支持自定义域名和自动 HTTPS，Railway 的容器是常驻的（WebSocket 不会被打断，这点很关键——很多 serverless 平台不支持长连接）。

### 第 0 步：注册账号

- [Railway](https://railway.app)（后端 + Postgres）
- [Vercel](https://vercel.com)（前端）
- [Cloudflare](https://dash.cloudflare.com)（R2 对象存储，创建账号后进入 R2 面板）

三个都可以直接用 GitHub 账号登录，会自动有权限访问这个仓库。

### 第 1 步：对象存储（Cloudflare R2）

1. Cloudflare 面板 → R2 → Create bucket，起名比如 `teleop-episodes`。
2. R2 → Manage R2 API Tokens → 创建一个有读写权限的 API Token，记下：
   - `Access Key ID`
   - `Secret Access Key`
   - Bucket 的 endpoint，形如 `https://<account_id>.r2.cloudflarestorage.com`
3. 这一步不用建表建库，先把这三个值记下来，下一步要用。

> 为什么选 R2 而不是 AWS S3：R2 出网流量免费（S3 按流量收费），视频这种大文件场景下能省不少钱。代码完全不用改，`backend/app/storage.py` 走的是标准 S3 协议。

### 第 2 步：后端 + 数据库（Railway）

1. Railway → New Project → Deploy from GitHub repo → 选这个仓库，Root Directory 填 `backend`（Railway 会自动识别 `backend/Dockerfile`）。
2. 同一个 Project 里 → New → Database → Add PostgreSQL。Railway 会自动生成一个 `DATABASE_URL`，并且能在后端服务里直接引用（`${{Postgres.DATABASE_URL}}`）。
3. 给后端服务配置环境变量（Settings → Variables）：

   ```
   DATABASE_URL=${{Postgres.DATABASE_URL}}
   JWT_SECRET=<生成一个随机长字符串，见下方>
   ACCESS_TOKEN_EXPIRE_MINUTES=1440

   S3_ENDPOINT_URL=https://<account_id>.r2.cloudflarestorage.com
   S3_PUBLIC_ENDPOINT_URL=https://<account_id>.r2.cloudflarestorage.com
   S3_ACCESS_KEY=<R2 Access Key ID>
   S3_SECRET_KEY=<R2 Secret Access Key>
   S3_BUCKET=teleop-episodes
   S3_REGION=auto

   CORS_ORIGINS=["https://你的前端域名.vercel.app"]
   ```

   生成 `JWT_SECRET`（本地跑一下）：
   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

   `CORS_ORIGINS` 先随便填一个占位值也行，等第 3 步拿到 Vercel 域名后回来改。

4. Railway 会自动跑 `uvicorn app.main:app --host 0.0.0.0 --port 8000`（Dockerfile 里定义好的），部署完会给一个形如 `xxx.up.railway.app` 的域名，先访问 `https://xxx.up.railway.app/health`，看到 `{"status":"ok"}` 说明数据库连上了、表也建好了（启动时自动 `create_all`）。

5. 建第一个管理员账号。Railway 项目页 → 后端服务 → 右上角有个 "运行一次性命令" 的入口（或者装 [Railway CLI](https://docs.railway.app/guides/cli) 在本地跑 `railway run`）：

   ```bash
   railway run python -m app.seed
   ```

   会打印出一个 `admin@example.com` 超级管理员账号，**记下密码，登录后立刻改掉**（目前没有"改密码"页面，需要的话可以直接改数据库，或者告诉我，我可以加一个改密码接口）。

### 第 3 步：前端（Vercel）

1. Vercel → Add New Project → 选这个仓库 → **Root Directory 选 `frontend`**（这一步容易漏，Vercel 默认会去找仓库根目录的 `package.json`，这个仓库的前端在子目录里）。
2. 环境变量（Project Settings → Environment Variables）：
   ```
   NEXT_PUBLIC_API_URL=https://xxx.up.railway.app
   ```
   填第 2 步拿到的 Railway 后端域名。**这个变量是在构建时被打包进静态文件的**，改了之后要重新部署（Redeploy）才会生效，不是重启就行。
3. 部署完，Vercel 会给一个 `xxx.vercel.app` 域名。回到 Railway，把后端的 `CORS_ORIGINS` 改成这个真实域名：
   ```
   CORS_ORIGINS=["https://xxx.vercel.app"]
   ```
   改完后端会自动重启。**这一步不做的话，前端能打开但登录会失败**（浏览器会拦截跨域请求）。

### 第 4 步：验证

打开 `https://xxx.vercel.app/login`，用 seed 脚本给的 `admin@example.com` 登录，应该能看到空的 dashboard（还没有机器人上传过数据，是空的很正常）。

如果登录失败：
- 打开浏览器控制台看报错。`Failed to fetch` 通常是 `NEXT_PUBLIC_API_URL` 填错或者后端还没起来。
- CORS 报错（"has been blocked by CORS policy"）通常是 `CORS_ORIGINS` 没配对，注意协议(`https://`)和结尾不能带斜杠。

### 第 5 步：创建真实的组织/用户/机器人

**现在前端还没有"创建机器人"的管理页面**（这是下一步该加的功能），目前得靠 API 直接建。用 seed 脚本给的管理员账号登录拿 token，然后：

```bash
API=https://xxx.up.railway.app

# 1. 登录拿 token
TOKEN=$(curl -s -X POST $API/auth/login \
  -d "username=admin@example.com&password=<密码>" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

# 2. 建一个组织（比如你们自己的公司）
curl -s -X POST $API/orgs -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name": "我的机器人公司"}'
# 记下返回的 org id

# 3. 在这个组织下建一个管理员账号（以后不用每次都用 superadmin 登录）
curl -s -X POST $API/orgs/<org_id>/users -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"email": "you@company.com", "password": "换成真实密码", "role": "org_admin"}'

# 4. 建一台机器人，拿它的 API Key（只会显示这一次，立刻保存好）
curl -s -X POST $API/robots -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name": "arm-01"}'
```

如果要把某台机器人的数据共享给客户公司账号看：

```bash
# 先建客户公司的 org 和账号（同上），然后：
curl -s -X POST $API/robots/<robot_id>/shares -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"org_id": "<客户公司的 org_id>"}'
```

### 第 6 步：机器人端配置

机器人控制机上（不需要部署，直接装库）：

```bash
pip install -e /path/to/teleoperation_dataset_website/sdk
# 或者把 sdk 目录打包发布后 pip install teleop-uploader

export TELEOP_API_URL=https://xxx.up.railway.app
export TELEOP_ROBOT_API_KEY=rk_xxx   # 第 5 步拿到的
```

然后在采集脚本里用 `EpisodeRecorder`（见 `sdk/README.md` 和 `sdk/examples/`）。上传完几秒到几分钟内，dashboard 会自动出现这条 episode。

---

## 自定义域名

- **Vercel**：Project Settings → Domains，加你的域名，按提示改 DNS（一条 CNAME 或 A 记录），HTTPS 自动签发。
- **Railway**：Service Settings → Networking → Custom Domain，同样加一条 CNAME。

两边都配好域名后，别忘了同步更新：
- Railway 后端的 `CORS_ORIGINS` 改成新的前端域名
- Vercel 前端的 `NEXT_PUBLIC_API_URL` 改成新的后端域名，然后 Redeploy

---

## 自托管方案（如果要求数据不出内网/不出境）

仓库自带 `docker-compose.yml`（Postgres + MinIO + backend），适合部署在自己的服务器/内网机房：

```bash
git clone <repo>
cd teleoperation_dataset_website
docker compose up -d --build
docker compose exec backend python -m app.seed
```

前端单独构建部署（同一台机器或另一台都行）：

```bash
cd frontend
echo "NEXT_PUBLIC_API_URL=http://<后端服务器地址>:8000" > .env.local
npm install && npm run build
npm run start -- -p 3000
```

这条路上你需要自己处理：
- **HTTPS**：在前面挂一个 Nginx/Caddy 反向代理，Caddy 配好域名能自动签证书，比自己搞 certbot 省事。Nginx 要注意给 `/ws/feed` 单独配置 WebSocket 的 `Upgrade`/`Connection` 头，不然 WebSocket 连不上。
- **公网访问**：如果是内网部署但要给外部客户公司看数据，需要做端口转发/内网穿透，或者上云。
- **数据库备份**：`docker compose exec postgres pg_dump -U postgres teleop > backup.sql`，建议写个定时任务。
- **对象存储换成 MinIO**：MinIO 数据默认存在 docker volume 里，磁盘满了会导致上传失败，注意监控磁盘用量，比放在 R2/S3 更需要自己operate。

如果在国内且要用阿里云/腾讯云的 OSS 而不是 MinIO：OSS 有 S3 兼容模式，把 `S3_ENDPOINT_URL` 换成 OSS 的兼容端点、`S3_ACCESS_KEY`/`S3_SECRET_KEY` 换成 AccessKey，其余代码不用动。

---

## 上线前检查清单

- [ ] `JWT_SECRET` 换成了随机生成的长字符串，不是仓库里的默认值
- [ ] seed 脚本生成的 `admin@example.com` 密码已经改掉（或者干脆换成你自己的邮箱重新建一个 superadmin，把默认账号禁用）
- [ ] `CORS_ORIGINS` 只包含你真实的前端域名，没有遗留 `localhost`
- [ ] 对象存储的 API Key 权限是"仅这个 bucket 读写"，不是账号级别的全部权限
- [ ] 数据库有自动备份（Railway/RDS 这类托管数据库一般自带每日备份，自托管的要自己配）
- [ ] 机器人 API Key 只发给对应机器人，不要复用同一把 key 给多台机器人（方便日后单独吊销）

## 日常运维

- **看日志**：Railway 项目页面 → Deployments → 点进去有实时日志；自托管用 `docker compose logs -f backend`。
- **数据库 schema 要改字段怎么办**：现在用的是 `Base.metadata.create_all`，只能"建新表"，改已有表结构不会自动生效。字段变多之后建议引入 [Alembic](https://alembic.sqlalchemy.org/) 做迁移，这个仓库目前还没配，需要的话可以再加。
- **要扩容/多副本部署**：`backend/app/ws_manager.py` 目前是单进程内存广播 WebSocket 消息，开多个后端副本后，一个副本收到的新 episode 不会推给连在另一个副本上的用户。多副本部署前需要把它换成基于 Redis pub/sub 的广播（README 里也标注了这一点）。

## 大致费用（仅供参考，以官网定价为准）

- Railway：Hobby 档 $5/月起，含少量用量；后端+Postgres 这种轻量负载通常在这个档位内。
- Vercel：Hobby 档免费，个人/小团队用够了；要多人协作管理建议 Pro（$20/月起）。
- Cloudflare R2：存储 $0.015/GB/月，出网流量免费——视频数据集这种场景比 S3 便宜不少。

小规模（几台机器人、数据量不大）一个月大概 $10-20 就能跑起来。
