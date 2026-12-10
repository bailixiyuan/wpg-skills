---
name: wpg-jenkins-deploy
description: WPG 公司内部 Jenkins（http://10.10.15.132:28080）打包发版：列流水线、按用户给的分支/参数触发构建、后台等待结果并在完成或失败时通知。当用户说"用 Jenkins 打包/发版/跑流水线/build 某个流水线/上测试环境/上开发环境"，或给出 Jenkins 地址 + 流水线名要求构建时必须使用。缺分支、版本号等参数时先问用户，不要猜。
---

# WPG Jenkins 打包发版

平台：`http://10.10.15.132:28080`，本部门（GIS）默认目录 `view/GIS/job/dispatch-front/`。脚本：`scripts/jenkins.py`（纯标准库，无需 pip 安装）。

```powershell
$SK = "$env:USERPROFILE\.trae-cn\skills\wpg-jenkins-deploy\scripts\jenkins.py"
```

## 前置：登录检查

每次任务先跑：

```powershell
python $SK status
```

- `LOGGED_IN ...`：继续。
- `NOT_LOGGED_IN ...`：运行 `python $SK login`，自动弹出浏览器本地页面（`http://127.0.0.1:<随机端口>/<随机路径>`），用户自己填账号密码（或 API Token），验证通过后凭据存到 `~/.wpg-jenkins.json`，不写进任何仓库。
  - 浏览器没弹出就把脚本打印的地址发给用户手开；被沙箱拦截时用非沙箱模式执行。
  - AI 不代写密码；任何子命令遇到 401/403 也会自动弹登录页（弹窗需要用户操作，不要在前台空等超过 5 分钟）。

## 跨部门 / 其他视图的流水线

可以发其他部门、其他视图下的流水线，不需要用户提供路径，但**必须先真实拉取候选，绝不能凭名字猜路径或编号**：

1. 只知道名字/关键词 → `python $SK find --keyword <关键词>`，输出 `分组 » 流水线名`、最近构建号、结果、路径。
2. 用户给的是视图名 → `python $SK views` 确认真实视图，再 `find` 定位。
3. 候选有多条 → 原样列给用户选（AskUserQuestion，选项放真实候选），不要挑第一个。
4. 选定后先 `params --job <全名>` 拿真实参数，再按规则问分支/版本号。
5. `run --job <全名>` 找不到或重名时会以退出码 3 打印 `CANDIDATES`，同样原样转给用户。

`find` 最多给前 20 条带构建状态；关键词尽量带项目前缀（如 `waterpower-front`），结果太多就收窄关键词。

## 信息不全先问，不用默认值

**流水线、分支、版本号一律以实际流水线参数为准，用户没说就停下来问，绝不使用 Jenkins 页面默认值或自行推断。**

- **先看真实参数**：确定流水线后第一步必须跑 `python $SK params --job <流水线>`，看 `NEEDS_INPUT` 段：
  - `BRANCH <参数名>`：需要分支，`branches` 列出候选后问用户。
  - `VERSION <参数名> <说明>`：需要版本号，按说明里的格式问用户（如 `v3.6.6`）。
  - `REQUIRED <参数名>`：其他必填参数，同样问用户。
  - `NEEDS_INPUT none`：该流水线不需要额外输入，直接构建。
- **不要假设都存在**：有的流水线没有分支参数、有的只填版本号、有的两者都要。用户给的信息和实际参数对不上时（如给了分支但流水线没有 BRANCH），停下来说明实际参数并重新确认，不要硬塞。
- **流水线**：用户没给就 `python $SK jobs --keyword <关键词>` 或 `find --keyword` 列候选，原样列给用户选。
- **分支**：用 `--branch` 传。**问之前先跑 `python $SK branches --job <流水线>`，把全部可选分支列在提问正文里**；脚本会以 `BRANCH_REQUIRED`（退出码 3）拦住。
- **版本号**：用 `--param <参数名>=<值>` 传；脚本会以 `MISSING_PARAMS`（退出码 3）拦住，不会回落到默认值。
- **提问格式**：候选 ≤3 条时直接放进 AskUserQuestion 选项；候选较多（如分支几十条）时，先在正文列出完整清单，AskUserQuestion 只放 2-3 条常用的，用户可选 "Other" 输入完整值。
- 其他参数（名称不含 version/tag 且有空默认值）：用户没给时才允许用流水线默认值。
- 一次问清实际缺的项，用 AskUserQuestion，不要多轮挤牙膏。

## 后台执行（必须）

构建动辄十几分钟，**一律用 Shell 的 `run_in_background: true` 启动 run**，不要前台等，不要 sleep 或轮询输出：

- 启动后只回用户一句"已在后台构建，完成或失败会通知你"，本轮结束。
- 后台任务结束会自动通知；收到通知后再读输出文件汇总。
- 输出含 `BUILD_SUCCESS #n <流水线> <耗时> <链接>` → 通知用户：流水线、构建号、耗时、链接。
- 出现 `BUILD_FAILED` / `TRIGGER_FAILED` / `QUEUE_TIMEOUT` / `BUILD_TIMEOUT` / `BUILD_CANCELLED` → 立即通知失败，带上构建号和链接；失败日志已附在输出末尾，简要说明原因即可，不要展开全文。
- 构建进行中状态只在变化时输出 `BUILD_STATE`，不需要转播。

## 常用命令

```powershell
# 列 GIS 下的分组（Folder）/ 列全实例视图（View）
python $SK groups
python $SK views

# 全实例按关键词搜流水线（不受分组限制，输出「分组 » 名称」和路径）
python $SK find --keyword waterpower-front-dev

# 列流水线（默认查 dispatch-front，可用 --group 查其他分组），带最近构建号和结果
python $SK jobs --keyword dispatch
python $SK jobs --group dispatch-behind

# 列出该流水线可选的分支（询问分支前先跑这个）
python $SK branches --job dispatch-app-front-dev-219

# 看某条流水线的参数、下一次构建号、最近一次结果，以及需要用户提供哪些输入
python $SK params --job dispatch-app-front-dev-219

# 触发构建（分支必填；有版本号等必填参数用 --param）
python $SK run --job dispatch-app-front-dev-219 --branch <分支名>
python $SK run --job dispatch-app-front-dev-219 --branch <分支名> --param VERSION=1.0.0

# 查最近一次结果 / 看构建日志尾部 / 中止构建
python $SK last --job dispatch-app-front-dev-219
python $SK log --job dispatch-app-front-dev-219 --number 123 --tail 60
python $SK stop --job dispatch-app-front-dev-219 --number 155
```

`--job` 支持流水线全名或文件夹内名称；查找顺序：`dispatch-front` → GIS 其他分组 → 全实例搜索；重名时退出码 3 列出候选，让用户确认，不要自行挑第一个。

## 输出与退出码

- `jobs`：首行 `TOTAL n`，表头 `NAME LAST_BUILD RESULT TIME PATH`，制表符分隔，直接转表格给用户。
- `groups`：首行 `TOTAL n`，之后 `分组名\t路径`。
- `views`：首行 `TOTAL n`，之后 `视图名\t路径`。
- `find`：首行 `TOTAL n`，之后 `分组 » 流水线名\t#构建号\t结果\t路径`（前 20 条带状态）。
- `params`：`JOB` / `NEXT_BUILD` / `LAST_BUILD` / 每行 `PARAM`，最后 `NEEDS_INPUT` 段列出必须由用户提供的参数类型（BRANCH/VERSION/REQUIRED）。
- `branches`：首行 `TOTAL n`，之后每行一个分支值。
- `run`：`QUEUED ...` → `STARTED #n` → `BUILD_STATE ...` → `BUILD_SUCCESS` 或 `BUILD_FAILED` + 控制台尾部。
- 退出码：`0` 成功；`1` 构建失败/超时；`3` 需要用户选择或补参数。

## 注意

- 只触发构建，不在 Jenkins 之外做部署动作；用户说的"发版"指跑流水线。
- 构建成功后通知用户结果即可，不要自行重试失败构建；需要重跑先问用户。
- 凭据只在本机 `~/.wpg-jenkins.json`，不要打印、不要提交、不要写进仓库。
