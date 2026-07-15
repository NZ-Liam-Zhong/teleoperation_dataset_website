# Teleoperation Dataset Website

多台机器人做遥操作(teleoperation)时，把每一段 episode(图像帧 + 动作序列)近实时地上传到这个网站，不同公司/账号按权限查看。

## 架构总览

```
┌──────────────┐   1. 录制 episode (video + action parquet)
│ 机器人控制机  │──────────────────────────────┐
│ (Python/ROS) │                               │
│ teleop_uploader SDK                          │
└──────┬───────┘                               │
       │ 2. 请求预签名 URL (机器人 API Key 认证)  │
       ▼                                        ▼
┌──────────────┐  4. 注册 metadata      ┌──────────────┐
│   FastAPI    │◄────────────────────── │  对象存储      │
│   后端       │  3. 直传 video/parquet ▶│ (S3 兼容:     │
│ (Postgres)   │────────────────────────│ MinIO/S3/OSS) │
└──────┬───────┘                        └──────────────┘
       │ 5. WebSocket 推送 "episode_completed"
       ▼
┌──────────────┐
│  Next.js 前端 │  登录 → 按权限过滤的实时 episode 列表 → 视频+动作轨迹详情
└──────────────┘
```

- **上传不占后端带宽**：机器人先向后端要一个预签名 PUT URL，视频/动作数据直接传到对象存储，后端只处理轻量的 metadata 注册。
- **近实时**：episode 录制完成后几秒到几分钟内出现在网站上（不是录制过程中的直播视频流）。
- **多租户权限**：每个机器人属于一个所有者组织(org)；后端可以把某个机器人"共享"给别的公司账号，被共享的公司只能看到该机器人的数据，看不到其他机器人/公司的数据。

## 目录结构

```
backend/    FastAPI 后端 (鉴权、权限、episode 元数据、预签名上传、WebSocket 推送)
frontend/   Next.js 前端 (登录、实时 dashboard、episode 详情页)
sdk/        Python 上传 SDK (teleop_uploader，跑在机器人控制机上)
docker-compose.yml   本地开发用: Postgres + MinIO + backend
```

## 权限模型

- **Organization（组织/公司）**：你自己的公司、以及每个客户公司各是一个 org。
- **User（用户）**：属于一个 org，角色是 `superadmin`(你，看到全部) / `org_admin`(管理自己 org 的用户和机器人) / `org_viewer`(只读)。
- **Robot（机器人）**：属于一个所有者 org。
- **RobotShare（授权）**：把某个机器人共享给另一个 org，那个 org 的用户就能看到这个机器人产生的所有 episode。不共享则完全不可见。

这样"不同人/公司登录账号看到不同权限的数据"就是：给对应机器人建立/撤销 `RobotShare` 记录。

## 本地跑起来

### 1. 后端 + 依赖服务 (Postgres + MinIO)

```bash
docker compose up -d --build
docker compose exec backend python -m app.seed   # 建立 superadmin + 一个 demo 机器人，打印机器人 API Key
```

后端跑在 `http://localhost:8000`，MinIO 控制台在 `http://localhost:9001` (minioadmin/minioadmin)。

没有 docker 也可以直接跑（需要自己起 Postgres/MinIO，或改 `backend/.env` 指向已有的 S3/RDS）：

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # 按需修改
python -m app.seed
uvicorn app.main:app --reload
```

### 2. 前端

```bash
cd frontend
cp .env.local.example .env.local   # NEXT_PUBLIC_API_URL 指向后端
npm install
npm run dev
```

打开 `http://localhost:3000`，用 seed 脚本打印的 `admin@example.com` 登录。

### 3. 机器人端试传一条 episode

```bash
cd sdk
pip install -e .
export TELEOP_API_URL=http://localhost:8000
export TELEOP_ROBOT_API_KEY=rk_xxx   # seed 脚本打印的 demo 机器人 key
python examples/basic_usage.py
```

上传完成后几秒内，dashboard 会自动出现这条 episode（WebSocket 推送，不用刷新页面）。

## 生产环境要换什么

- **对象存储**：把 `S3_ENDPOINT_URL`/`S3_ACCESS_KEY`/`S3_SECRET_KEY` 换成 AWS S3、Cloudflare R2、阿里云 OSS(S3 兼容模式) 等，代码不用改。
- **数据库**：换成真实的 Postgres(RDS / 云数据库)，把 `DATABASE_URL` 指过去。当前用 `Base.metadata.create_all` 建表，schema 需要演进时应换成 Alembic migration。
- **WebSocket 推送**：目前是单进程内存广播，如果后端要多副本部署，需要把 `ws_manager.py` 换成基于 Redis pub/sub 的广播。
- **JWT_SECRET**：生产环境必须换成随机长密钥。

## 下一步可以做的

- 多摄像头同步播放（当前只有主摄像头能在详情页播放）
- 机器人自助注册/在线状态心跳
- 按 org 的用量/存储统计面板
- 数据集导出（打包成 LeRobot 格式供训练使用）

## 已知的 MVP 取舍（不是 bug，但生产前应该知道）

这些是经过review后有意保留、没有修的架构级简化，代码里都有注释标注：

- **前端登录态**：JWT 明文存 `localStorage`，24 小时过期后直接跳登录页，没有 refresh token。生产环境如果要提高安全性，应该换成 httpOnly cookie + refresh token 轮换。
- **主键类型**：所有表用 `String` 存 UUID，不是 Postgres 原生 `UUID` 类型，存储/索引会稍大一点。数据量不大的情况下没影响，但迁移到原生类型需要一次性 DB migration，越早做越省事。
- **WebSocket 推送是单进程内存广播**：见上面"生产环境要换什么"，多副本部署前必须换 Redis pub/sub。
- **Episode 上传是幂等的，但没有自动清理机制**：机器人用同一个 `client_episode_id` 重试不会产生重复 episode，但如果一个 episode 卡在 `uploading` 状态很久（比如机器人半途断电），目前没有后台任务自动标记它为 `failed`——需要手动清理或加一个定时任务。
