---
title: FastGPT
permalink: fastgpt-setup
description: 记录 FastGPT 本地部署：拉取仓库、处理分支分叉、构建镜像并用编排启动服务。
socialDescription: 记录 FastGPT 拉取代码、构建镜像与编排启动的本地部署步骤。
tags:
  - AI
date: 2023-11-07 11:35
modified: 2025-11-15 21:02
---

# 拉取 github 最新代码
如报错：
```bash
fatal: Need to specify how to reconcile divergent branches.
```
运行：
```bash
git config pull.rebase false
```

# 构建 docker 镜像
项目根目录下执行 ：
```bash
docker build -t my/fastgpt --build-arg name=app .
```

# docker -compose 快速启动
复制 `files/deploy/my/docker-compose.yml` 到新目录，并修改 `远程配置请求地址` 环境变量。

在新目录下执行：
```bash
docker-compose pull
docker-compose up -d
```

项目访问路径：`http://localhost:3000/`