---
title: MuseAI 设想
permalink: muse-ai-concept
description: 记录面向大众的智能代理产品设想：客户端命令行作为运行时，后端统一管理账号、模型密钥以及角色与能力市场，前端提供网页界面。强调角色与能力可以组合、能够自进化，并可通过协议接入外部服务，从而形成可扩展的应用架构。
socialDescription: 概括这款智能代理在客户端、后端和前端上的分工，以及角色与能力可以组合、持续进化的设计思路。
tags:
  - AI
aliases:
  - muse-ai 设想
date: 2026-06-15 10:19
modified: 2026-12-31 13:27
---

我想开发一个 AI Agent 应用，叫做 MuseAI，是想做成一个面向大众的产品，当然现在只有我自己在用。下面是我的初步想法：

## 应用架构

整个应用分为三个部分：

1. 客户端 cli 程序：这个程序会是 agent runtime，用户可以安装到个人电脑或云端服务器，运行启动一个 http 服务
	- Node.js 程序，通过 npm 进行分发，只需要 Node.js 环境，一行 `npm i -g muse` 就可以安装
	- agent runtime 基于 pi HermesAgent 进行构建 「链接」
2. 后端：
3. 前端 web 页面：

### 客户端 cli

agent runtime 层：

- 基于 pi HermesAgent 进行构建，只 import `@earendil-works/pi-agent-core` 和 `@earendil-works/pi-ai`，不使用 `@earendil-works/pi-coding-agent`（可参考）

持久化层：

本地安装的"角色"和"能力"，以及如何组合

```dir
# 示例目录结构
~/.muse/
    agents/
    skills/
    ...
```

daemon 层：

- http + SSE
- 会话管理、agent 聊天、……
- agent 管理、"角色"管理、"能力"管理、……

### 后端

- 账号管理、注册、登陆
- 基于 `@earendil-works/pi-ai` 的 LLM Provider 管理（apikey 等信息不放到客户端 cli，而是在后端统一管理）
- agent、"角色"、"能力"市场，用户可上传（需审核）、下载
- 多客户端 cli 管理（一个账号可以有多个客户端 cli）
- 后端还会有很多服务，cli 通过 MCP 等方式接入，比如：[markitdown](https://github.com/microsoft/markitdown)、[headroom](https://github.com/chopratejas/headroom) 等

因为需要 Node.js、Python、Redis 等环境，所以使用 docker compose 吧，本地开发环境和将来部署到服务器都比较简单

### 前端

- 账号管理、注册、登陆
- 多客户端 cli 管理
- 设置页面：中英文、深色/浅色、界面主题、LLM Provider、……
- agent、"角色"、"能力"市场浏览、安装下载
- 当前 cli 已有的agent、"角色"、"能力"管理
- 会话管理与聊天

会话：

- 树形 session 结构，可以从某个节点分叉
- 查看树形结构

聊天：

1. 流式 markdown 渲染，thinking、tool call 展示
2. 输入框
	- steer、followUp
	- 附件（如图片、pdf 等文件）
	- 切换模型、思考等级……
	- @引用文件、/调用 skill、……

输入框多模态我想的是：附件展示到输入框上面，下面输入框通过@引用。实际发给 LLM 的内容应该是：

```text
我想做一个xxx，@[1]是我的产品文档，类似于@[2]这样的效果

---
[1]: /user/xxx/document/prd.md
[2]: /user/xxx/download/1.png
```

LLM 通过 read 等工具进行读取

## 关键设计

### 可组合

我想的是 agent 不是写死的，而是可以自由组合的。我的认知里一个 agent = 角色（system prompt） + 能力（tools、skills、MCPs）（不知道我理解的对不对，可以反驳我或帮我补充）。

所以 MuseAI 提供不同的 prompt、tools、skills、MCPs。MuseAI 会内置一些核心的，也可以进行扩展，如：

- AI 自己编写
- 用户告诉 AI：帮我装 https://github.com/userxxx/skills 这个 skill
- 用户也可以上传到 MuseAI 市场供其他人下载使用

也就是说会有商店提供角色库和能力库（后端接口），用户可以在 web 页面下载安装。之后可以新建 agent，选择它的角色和能力进行组装。角色和能力本身就只是资产，只有组装成 agent 才能真正运行。

当然上面说的这些步骤都是用户做的，但之后会是 AI 做的，比如用户说："帮我实现下这个功能，【功能文档】"

- AI 发现已经有 agent 会直接使用，没有的话就：
- AI 组装一个 coding agent 进行工作
- 之后还能做成 Workflow：coding -> test & review -> commit -> deploy 这样

### 自进化

- 会有记忆系统，可以跨会话记忆
- 对话完成或者什么时候会有一个审查 agent 拿到聊天记录，分析 AI 的表现，这样可以对 prompt 和 skills 等进行优化，或者对整个系统进行观察和优化
- 也不一定直接改 prompt 和 skills，而是把观察到的问题和建议的优化项都发给用户，让用户知道是如何自进化的。或者直接改，告诉用户改了啥

## 其他

- 之后还会做 Workflow、多 Agent 编排等内容，现在还没有想好
