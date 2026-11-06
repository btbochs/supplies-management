# 施工现场物资管理系统

基于 Django 5.2 LTS + PostgreSQL 18 的施工现场物资管理系统，全部中文界面。

## 环境要求

- Python 3.13（由 uv 自动管理，见 `.python-version`）
- [uv](https://docs.astral.sh/uv/)
- Docker Engine + Docker Compose（用于运行本项目自带的 PostgreSQL 18，**不连接本机已有的 PostgreSQL**）

## 首次准备

```bash
# 1. 复制并编辑本地配置（密码已写在 .gitignore 中，不会提交）
cp .env.example .env
# 按需修改 .env 中的密码；POSTGRES_PORT 默认 5433，避开本机已有 PostgreSQL

# 2. 启动本项目的 PostgreSQL 18
docker compose up -d db

# 3. 安装 Python 依赖（首次会自动下载 Python 3.13）
uv sync

# 4. 建表（连接容器内的 PostgreSQL）
uv run python manage.py migrate

# 5. 启动开发服务器，访问 http://127.0.0.1:8000/admin/
uv run python manage.py runserver
```

## 常用命令

```bash
docker compose up -d db              # 启动 PostgreSQL
docker compose down                  # 停止容器（数据保留在命名卷 supplies-db-data）
docker compose down -v               # 停止并清空数据（慎用，会丢失所有数据）
docker compose ps                    # 查看容器状态，包含健康检查
docker compose logs -f db            # 查看 PostgreSQL 日志

uv run python manage.py migrate      # 应用迁移
uv run python manage.py makemigrations  # 生成迁移
uv run python manage.py runserver    # 本地开发
uv run python manage.py createsuperuser  # 创建运维超级用户（仅运维用）

uv run pytest                        # 运行测试（自动创建/删除测试库）
uv run ruff check .                  # 静态检查
uv run ruff format .                 # 格式化
```

## 进入 psql 排查

应用账号（不能执行超级用户操作，但能 `CREATEDB`）：

```bash
docker exec -it supplies-db psql -U supplies -d supplies
```

超级用户（仅运维）：

```bash
docker exec -it supplies-db psql -U postgres
```

## 备份与恢复

备份（在宿主机执行）：

```bash
mkdir -p backups
docker exec supplies-db pg_dump -U supplies -Fc supplies > backups/supplies_$(date +%Y%m%d_%H%M%S).dump
```

恢复（将备份文件复制进容器再 pg_restore，或直接用 -h 127.0.0.1 从宿主机连接）：

```bash
# 在容器外直接恢复（需要本机安装 postgresql-client）
PGPASSWORD=<app-pwd> pg_restore -h 127.0.0.1 -p 5433 -U supplies -d supplies --clean backups/xxx.dump
```

## 数据持久化

- 数据库文件保存在 Docker 命名卷 `supplies-db-data`，`docker compose down` 后再 `up` 数据依然存在。
- 上传的附件（T10 之后实现）会放在 `media/`，已在 `.gitignore` 中排除。

## 目录结构

```
config/            Django 配置（settings 读 .env）
apps/
  core/            基础数据（物资、供应商、标准号等）
  planning/        需求计划
  procurement/     采购合同
  warehouse/       收料、库存、领料、退料
  attachments/     统一附件
  reports/         Excel 报表导出
docs/
  design.md        数据库设计文档（唯一需求依据）
  templates/       现场 Excel 表样
  seed/            种子数据
tests/
docker/
  initdb/          数据库初始化脚本（首次启动自动执行一次）
```

## 角色与权限（后续任务 T12 实现）

系统用户分三类：计划员、信息管理员、仓库管理员；Django 超级用户仅用于运维。
