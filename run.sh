#!/bin/bash
# Mac / Linux：一键启动后端
# 用法：chmod +x run.sh && ./run.sh
# 启动后不要关这个终端，打开 http://127.0.0.1:8000/docs 看接口文档
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "正在创建虚拟环境..."
  python3 -m venv .venv
fi
.venv/bin/pip install -q -r requirements.txt
echo "启动中，看到 Application startup complete 后打开浏览器..."
.venv/bin/uvicorn main:app --reload --port 8000
