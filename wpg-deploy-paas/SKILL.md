---
name: wpg-deploy-paas
description: WPG PaaS 平台一句话发版：查流水线、打包镜像、等待构建、部署到指定环境并校验结果。当用户说"发版/发布/部署/打包/上测试环境/上开发环境/帮我发个版"，或给出环境+项目名要求上线时必须使用。流水线有多个近似名称时自动列出候选并让用户确认，信息不全时交互式追问。
---

# WPG PaaS 一句话发版

平台：`http://10.10.102.68:8877/wpg_paas/`。脚本：`scripts/paas.py`（依赖 `cryptography`）。

## 安装

1. 把本目录解压到 `%USERPROFILE%\.trae-cn\skills\wpg-deploy-paas\`（即 `~/.trae-cn/skills/`）。
2. `pip install cryptography`。
3. 首次使用运行 `login`，在浏览器页面填自己的平台账号密码（不会保存到本 skill 目录）。

## 前置：登录检查

每次任务先跑：

```powershell
python "$env:USERPROFILE\.trae-cn\skills\wpg-deploy-paas\scripts\paas.py" status
```

- `LOGGED_IN ...`：继续。
- `NOT_LOGGED_IN ...`：运行 `login`，自动打开浏览器本地页面（`http://127.0.0.1:<随机端口>/<随机路径>`），用户自己填账号密码，成功后 token 存到 `~/.wpg-paas.json`，不写进任何仓库：
  ```powershell
  python "$env:USERPROFILE\.trae-cn\skills\wpg-deploy-paas\scripts\paas.py" login
  ```
- 浏览器没弹出就把脚本输出的地址发给用户手开；被沙箱拦截时用非沙箱模式执行。
- AI 不代写密码；任何子命令遇到 401 也会自动弹登录页。

## 发版信息不全时先交互确认

一句话发版最少需要：**应用（gitName）+ 环境（测试/开发）**。缺什么问什么，用 AskUserQuestion 一次问清，不要猜：

- 只有"发个版"→ 问应用名和环境。应用名要 gitName 全名（如 `wpg-dispatch-app`），简称 `dispatch-app` 查不到部署记录。
- 同一应用有多条 CI 流水线时，用 `release --pipeline "<流水线名>"` 指定用户选中的那条。
- **流水线按环境靠名称区分**：名称含 `test`/`测试` 的是测试环境流水线，含 `dev`/`开发` 的是开发环境流水线。发测试只在含 `test`/`测试` 的里面选，发开发只在含 `dev`/`开发` 的里面选，不要选到另一环境的流水线。
- 同一应用在同一种环境下还有多条（如 `test4.0-...` 和 `test4.1-...`）→ 让用户确认用哪条，并说明每条对应的分支；**发之前核对流水线的分支已包含要发的提交**（`git branch -r --contains <commit>`），分支不对先告诉用户，不要直接发。
- 环境有多个近似项（如 4.6/4.1/4.5 测试环境）→ 脚本退出码 3 会打印候选，把候选原样列给用户选。
- 流水线有多个接近的（同一应用有测试/开发两条 CI）→ 同样退出码 3 打印候选，让用户确认。**不要自行挑第一个。**
- 分支不用问：由流水线的 `branchRule` 决定，脚本会打印出来。

## 后台执行（必须）

发版耗时很长（编译常十几分钟），**一律用 Shell 的 `run_in_background: true` 启动**，不要在前台等，也不要 sleep 或反复轮询输出：

- 启动后只回用户一句"已在后台执行，完成或失败会提示我"，本轮结束。
- 后台任务结束会自动通知；收到通知后再读输出文件（`output-file`）汇总。
- 输出里出现 `DEPLOY_SUCCESS` → 报成功（应用、镜像、环境、时间）。
- 出现 `BUILD_FAILED` / `DEPLOY_FAILED` / `TRIGGER_FAILED` / `BUILD_TIMEOUT` / `DEPLOY_TIMEOUT` → 立即报失败，带上是哪个阶段、哪个状态、查看链接。
- 轮询过程只在阶段状态变化时输出一行，中间不需要向用户播报。

## 一句话发版（推荐）

```powershell
python ...\paas.py release --project wpg-wise-dispatch-front --env test
# 同一应用有多条流水线时指定用户选中的那条
python ...\paas.py release --project wpg-dispatch-app --pipeline "测试发这个test4.1-dispatch-app" --plan "PaaS版公共平台4.6测试环境"
```

自动完成：按应用反推环境 → 找 CI 流水线 → 触发打包 → 轮询构建（含编译/构建镜像等阶段）→ 按 `分支-commit前8位` 定位镜像 → 触发部署 → 轮询部署状态 → 打印 `DEPLOY_SUCCESS`。

- 环境也可用完整名称：`--plan "PaaS版公共平台4.6测试环境"`。
- 构建慢是正常的（编译十几分钟），脚本默认等 60 分钟。
- 成功标志：输出含 `DEPLOY_SUCCESS <应用> <镜像> <环境> 更新于 <时间>`。只有看到它才能告诉用户"部署成功"，否则如实报告失败/超时。
- `release`、`build --wait`、`deploy --wait` 都适合后台运行；不带 `--wait` 的命令是瞬时查询，可前台跑。

## 分步命令

```powershell
# 找环境/项目（拿 planId）
python ...\paas.py plans --keyword 公共平台
# 找 CI 流水线：关键词同时按流水线名和应用名（gitName）搜索，用项目名即可列出该项目的全部流水线
python ...\paas.py pipelines --keyword wpg-wise-pipe-front
# 触发打包（--wait 等到结束）
python ...\paas.py build --pipeline 智能调度测试环境 --wait
# 查最近一次构建
python ...\paas.py build-status --pipeline 智能调度测试环境
# 查镜像 tag（最新在前）
python ...\paas.py images --app wpg-wise-dispatch-front --env test
# 部署指定镜像
python ...\paas.py deploy --app wpg-wise-dispatch-front --image dev-ch-c7f48172 --env test --wait
# 查部署状态
python ...\paas.py deploy-status --app wpg-wise-dispatch-front --env test
```

`build` / `build-status` 的 `--pipeline` 支持流水线 id、完整名称、或 gitName 关键词；多候选时退出码 3 并列候选。

## 输出约定

- `plans` / `pipelines` / `images`：首行 `TOTAL n`，之后制表符分隔，直接转表格给用户。
- 构建轮询逐行打印 `已过秒数 状态 分支 commit8 各阶段=状态`。
- 退出码：`0` 成功；`1` 构建/部署失败；`3` 存在歧义，需要用户选择。

## 注意

- 部署成功以平台记录 `status=success` 且 `updateTime` 已更新为准；如需进一步核对 K8s 实际镜像，可在浏览器里查 `localStorage['paas__console__token']` 对应的 deployment 镜像。
- 源码检测等非镜像阶段失败不影响镜像产出，但构建整体 `failed` 时不要继续部署。
- 镜像 tag 规则：`<分支>-<commit前8位>`，时间倒序；`release` 找不到精确 tag 时会取构建开始后最新的一条。
