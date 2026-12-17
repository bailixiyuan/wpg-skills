---
name: wpg-create-jira
description: 在 WPG Jira（jira.cloud4water.com）创建、查询项目与工单，统计某人某年完成数量。当用户说"提个任务/建工单/提 Jira/给某人提需求/提 bug"或"查一下项目/有哪些任务、故事、子任务""今年完成了多少/按项目统计"时必须使用。创建时自动读取项目必填字段（项目、问题类型、所属产品、所属事业部、任务类型、计划时间、工作量等）；若当前用户配置了该项目默认值，先询问是否使用，再确认概要和描述。
---

# WPG Jira 提工单

只做两件事：查询项目/工单；把"提任务要填一堆必填字段"变成"给标题和负责人"。

## 场景扩展

本文档的命令没覆盖用户要的场景时（新统计口径、特殊字段、跨项目对比等）：先用现有命令或临时 REST 调用把结果交付；**执行成功后主动问一句**"这个场景要不要补进 skill 说明？"用户同意后，把可复用的命令示例补到对应章节并跑一遍确认。不要跳过交付直接问，也不要擅自改 skill。

## 前置：登录检查

凭据按顺序读取：环境变量 `WPG_JIRA_USER` / `WPG_JIRA_PASS`，否则读 `~/.wpg-jira.json`。

**每次开始任务前先检查登录状态**：

```powershell
python "$env:USERPROFILE\.trae-cn\skills\wpg-create-jira\scripts\jira.py" status
```

- 输出 `LOGGED_IN <显示名>`：直接继续。
- 输出 `NOT_LOGGED_IN ...`：运行 `login`，会自动打开浏览器登录页（`http://127.0.0.1:<随机端口>/<随机路径>`），用户在网页里填账号密码并提交，页面显示「登录成功」即完成，不需要敲任何账号密码：
  ```powershell
  python "$env:USERPROFILE\.trae-cn\skills\wpg-create-jira\scripts\jira.py" login
  ```
  脚本阻塞等待网页提交（最长 5 分钟），成功后才写入凭据；超时或未完成则重跑 `status` 确认。
- 浏览器没自动弹出时，把脚本输出的地址发给用户手动打开。
- 执行 `login` 时**必须**使用非沙箱模式（沙箱会拦截写入 `~/.wpg-jira.json`，导致登录页提交后报 PermissionError、凭据未保存）；其他子命令沙箱内即可。
- 任何子命令发现未登录时也会自动打开浏览器登录页，不会卡在无交互终端。
- AI 不要代写密码，也不要把密码写进任何仓库文件。
- AI 执行命令时**不要**内联设置 `WPG_JIRA_USER` / `WPG_JIRA_PASS` 绕过登录流程。
- 换账号或密码失效（HTTP 401）时，重跑 `login` 覆盖即可。

## 查询项目与工单

- 列出所有可见项目和 key：
  ```powershell
  python ...jira.py projects
  ```
- 看单个工单的字段（默认全量，字段多时可裁剪）：
  ```powershell
  python ...jira.py get DDRJYY-312
  python ...jira.py get DDRJYY-312 --fields summary,status,assignee,duedate
  ```
- 批量查工单，支持完整 JQL，或 `--project` + `--type` 简写（等价于 `project = X AND issuetype = "Y" ORDER BY key ASC`）：
  ```powershell
  python ...jira.py search --jql "project = DDRJYY AND issuetype = 故事 ORDER BY key"
  python ...jira.py search --project DDRJYY --type 故事 --max 100
  python ...jira.py search --jql "assignee = <username> AND status != Done"
  ```
  输出首行 `TOTAL 总数`，之后每行 `KEY  状态  负责人  概要`（制表符分隔，方便直接转表格）。`--max` 默认 50，只查第一页。
- 统计某人当年已完成工单数（按项目分组，默认当前登录人、全部问题类型）：
  ```powershell
  python ...jira.py stats
  python ...jira.py stats --year 2025 --assignee <username> --type 任务
  ```
  口径：`assignee` + `statusCategory = Done` + `resolutiondate` 落在指定年份；输出首行 `YEAR 2026 TOTAL 313`，之后每行 `项目key  项目名  数量`，按数量降序。不加 `--type` 包含故事/任务/子任务/缺陷等全部类型。
- 常用 JQL：`issuetype = 故事`（Story）、`issuetype = 子任务`、`parent = DDRJYY-312`、`status = 待评审`、`sprint in openSprints()`。
- 查子任务/父任务关系用 `get KEY` 看 `subtasks` / `parent` 字段。

## 流程

1. **先确定项目：匹配不上就给出具体候选让用户选，不要让用户凭记忆提供**：
   - 用户给的项目名/key 能唯一匹配：直接用。
   - 用户没给项目、项目找不到、或匹配到多个候选：先跑 `projects`，按关键词模糊过滤后给出 2-4 个具体候选（项目 key + 项目名）。agent 环境用 AskUserQuestion 让用户点选，终端环境给编号列表；只有完全没有候选时才让用户补充关键词。
2. **项目确认后列出该项目 Epic，让用户选**：
   - 先查 Epic：
     ```powershell
     python ...jira.py search --jql "project = <KEY> AND issuetype = Epic ORDER BY key ASC" --max 100
     ```
   - 把 Epic key + 名称作为候选项（AskUserQuestion 或编号列表）让用户选，同时提供「不挂 Epic」选项；只有用户明确选不挂才建普通工单。
   - 用户只报了 Epic 名称但查不到：优先从用户最近使用的项目、同名/相关项目的 Epic 中筛出候选让用户选；仍无候选时才让用户补充项目或 Epic key，不要跨项目穷举。
   - 挂 Epic：create 不支持 Epic Link 字段（不在 create meta），创建成功后用 `PUT /rest/api/2/issue/<KEY>` 设置 `{"fields":{"customfield_10100":"<EPIC_KEY>"}}`（字段 id 以同项目已有工单为准）。
3. 收集概要、问题类型（按项目 `meta` 的可选类型选，有「任务」用任务，没有就用「故事」）、负责人（username 或中文名，需先转 username）、描述。
4. 查必填字段和可选值：
   ```powershell
   python "$env:USERPROFILE\.trae-cn\skills\wpg-create-jira\scripts\jira.py" meta XS260727 --type 任务
   ```
5. 检查当前用户是否有该项目默认值（`~/.wpg-jira-defaults.json`）：
   - 有：把默认字段列给用户，询问"是否按这些默认值提交？"；用户同意才在命令里加 `--use-defaults`，不同意就按实际字段用 `--field` 传。
   - 无：直接按必填字段收集值。
   - 默认值只属于当前用户，不随 skill 分享，也不要写回 skill 目录。
6. 先 dry-run 检查 payload，确认无误再正式创建：
   ```powershell
   python ...jira.py create --project XS260727 --type 任务 --summary "标题" --desc "描述" --assignee <username> --use-defaults --dry-run
   python ...jira.py create --project XS260727 --type 任务 --summary "标题" --desc "描述" --assignee <username> --use-defaults
   ```
7. 缺必填字段时：终端里会逐项交互提问（有可选值的列编号，多选可用 `1,3`）；agent 环境先用 `meta` 的 `allowedValues` 生成候选项，用 AskUserQuestion 或编号列表让用户点选（2-4 个，必要时分批），不要让用户凭记忆填，再用 `--field` 补齐重跑。
8. 用户提供了图片、截图或文件时，创建后立即上传（可多个）：
   ```powershell
   python ...jira.py attach DDRJYY-369 "C:\path\a.png" "C:\path\b.pdf"
   ```
9. 把返回的 `CREATED XS260727-7 http://.../browse/XS260727-7` 链接回给用户，并列出实际填入的字段和已上传附件。

## 关键参数

- `--field "字段名=值"`：覆盖默认值；多选字段用逗号分隔；接受值的名称或 id。
- `attach KEY 文件...`：上传附件，也可用于给已有工单补附件。用户消息里带的图片保存到本地后用绝对路径传。
- `comment KEY --body "内容"`：给已有工单加注释。
- `del-comment KEY --id 注释id`：删除注释；id 从 `GET /rest/api/2/issue/KEY/comment` 取。需要项目「删除评论」权限，否则返回 400，此时只能改为编辑注释或找项目管理员开权限。
- `--desc` 可省略，默认等于概要。
- 负责人用 Jira username（如 `zhangsan`）。只有中文名时先查：
  ```powershell
  curl.exe -s -u "$env:WPG_JIRA_USER:$env:WPG_JIRA_PASS" "http://jira.cloud4water.com/rest/api/2/user/search?username=<中文或拼音>"
  ```
  取 `name` 字段，不要猜。
- 日期字段支持 `today`；需要指定日期用 `--field "计划开始时间=2026-12-05" --field "计划结束时间=2026-12-20"`。用户明确给了时间就不要用默认值。

## 用户默认值

默认值按当前用户存放在 `~/.wpg-jira-defaults.json`，不放在 skill 目录，避免分享给同事时带上个人配置。脚本只有显式传 `--use-defaults` 时才应用。

格式：

```json
{
  "XS260727": {
    "issuetype": "任务",
    "fields": {
      "任务类型": "后端",
      "所属产品": "调度系统3.0+",
      "所属事业部": "管网调度事业部",
      "计划开始时间": "today",
      "计划结束时间": "today",
      "工作量（天）": 1
    }
  }
}
```

创建前先读该文件，把项目默认值展示给用户并询问是否使用；同意才加 `--use-defaults`，不同意则逐项用 `--field` 指定。新项目第一次创建前必须跑 `meta` 确认必填项和可选值，不要猜。

## 注意

- `reporter` 必填但默认当前登录人，不用传。
- 接口失败会返回 Jira 原始错误（含缺失字段名），按提示补 `--field` 后重试。
- 只做查询（项目/工单/JQL）、创建、注释增改删、附件；不改状态，需要流转时直接调 REST API。
- 返回码 201 表示创建成功，204 表示更新/附件成功。
