#!/bin/bash
# docker-entrypoint-initdb.d 脚本：使用环境变量 APP_USER / APP_PASSWORD / APP_DB
# 创建应用账号（非超级用户，带 CREATEDB 权限，pytest-django 需要建测试库）及应用数据库。
# 超级用户（postgres）的密码由 docker-compose 经 POSTGRES_PASSWORD 注入。
set -euo pipefail

echo "[initdb] 创建应用账号 ${APP_USER} 与数据库 ${APP_DB}"

psql -v ON_ERROR_STOP=1 --username postgres --dbname postgres <<SQL
CREATE USER ${APP_USER} WITH PASSWORD '${APP_PASSWORD}' CREATEDB;
CREATE DATABASE ${APP_DB} OWNER ${APP_USER};
SQL

echo "[initdb] 完成"
