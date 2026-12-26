# 研究工作台部署

## 本机启动

~~~powershell
cd F:\Codex\codex\codex-project\research-agent
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run workbench.py --server.address 127.0.0.1
~~~

打开 http://localhost:8501 。按 Ctrl+C 停止。

## 容器运行

安装并启动 Docker 后，在项目目录运行

~~~powershell
docker compose up --build -d
docker compose logs -f
~~~

访问 http://localhost:8501 。停止服务使用

~~~powershell
docker compose down
~~~

任务数据库保存在 workbench_data 数据卷。项目 .env 可配置 DEEPSEEK_API_KEY、DEEPSEEK_MODEL 和 OPENALEX_API_KEY。容器构建不会复制 .env。

## 云端部署

选择支持容器和持久卷的平台，使用本项目 Dockerfile 构建镜像，服务端口设为 8501，将持久卷挂载至 /app/data，并通过平台环境变量提供模型密钥。部署后使用平台分配的网址访问。

当前版本使用共享 SQLite 历史记录，适用于个人工作台。面向多人公开使用前需要单独设计账号、任务隔离与数据管理。云端部署需选择平台并配置账号，费用由所选平台决定。
