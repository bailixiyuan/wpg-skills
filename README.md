# wpg-skills

WPG 内部效率技能包（TRAE / Claude Skills）。一句话交付：提 Jira、PaaS 发版、Jenkins 打包、工时日报。

![技能海报](assets/poster.png)

> 海报源文件：[docs/poster.html](docs/poster.html)（可改文案后重新导出），设计说明：[docs/design-philosophy.md](docs/design-philosophy.md)

## 包含技能

| 技能 | 用途 | 典型说法 |
| --- | --- | --- |
| `wpg-create-jira` | 创建 / 查询 Jira 工单，统计完成数量 | 提个任务、建工单、提 bug、查项目、今年完成了多少 |
| `wpg-deploy-paas` | PaaS 一句话发版（查流水线 → 打包 → 部署 → 校验） | 发个版、上测试环境、上开发环境 |
| `wpg-jenkins-deploy` | Jenkins 打包发版，后台等待并通知 | 用 Jenkins 打包、跑流水线、build 某个流水线 |
| `wpg-submit-daily-report` | 填 PMS 工时日报（存草稿 / 提交） | 写日报、填工时、存草稿 |

## 安装

克隆后复制到 TRAE 用户技能目录 `~/.trae-cn/skills/`。

Windows PowerShell：

```powershell
git clone https://github.com/bailixiyuan/wpg-skills.git
cd wpg-skills
.\install.ps1
```

`install.ps1` 会检查 Python，并把 4 个技能复制到 `%USERPROFILE%\.trae-cn\skills\`。

macOS / Linux：

```bash
git clone https://github.com/bailixiyuan/wpg-skills.git
mkdir -p ~/.trae-cn/skills
cp -r wpg-skills/wpg-* ~/.trae-cn/skills/
```

手动安装同理：把 `wpg-create-jira`、`wpg-deploy-paas`、`wpg-jenkins-deploy`、`wpg-submit-daily-report` 四个目录整个放进 `~/.trae-cn/skills/`。

装好后重启 TRAE，直接说需求即可自动触发；也可以输入 `/wpg-create-jira` 这类斜杠命令。

## 环境要求

- Python 3.9+
- `wpg-deploy-paas` 需要额外安装依赖：`pip install cryptography`
- 其余脚本只用 Python 标准库

## 首次登录

各技能首次使用会启动本机网页登录（`127.0.0.1` 随机端口），由使用者本人填写账号密码，凭据只保存在本机：

| 技能 | 凭据位置 |
| --- | --- |
| `wpg-create-jira` | `~/.wpg-jira.json` |
| `wpg-deploy-paas` | `~/.wpg-paas.json` |
| `wpg-jenkins-deploy` | `~/.wpg-jenkins.json` |
| `wpg-submit-daily-report` | `~/.cache/wpg-pms.json` |

仓库内不含任何账号、密码或令牌。凭据文件不会提交，也不会写进技能目录。

## 使用边界

- 技能指向 WPG 内网系统（Jira / PaaS / Jenkins / PMS / OA），**仅 WPG 内网环境可用**。
- 发版、提工单、提交日报都是写操作，执行前技能会先确认关键信息，不会自行猜测项目、分支或工时。
- `wpg-create-jira/defaults.json` 里的项目默认值按公司项目配置，换项目请自行补充。

## 目录结构

```
wpg-skills/
├── assets/poster.png
├── install.ps1
├── wpg-create-jira/
│   ├── SKILL.md
│   ├── defaults.json
│   ├── install.ps1
│   └── scripts/jira.py
├── wpg-deploy-paas/
│   ├── SKILL.md
│   └── scripts/paas.py
├── wpg-jenkins-deploy/
│   ├── SKILL.md
│   └── scripts/jenkins.py
└── wpg-submit-daily-report/
    ├── SKILL.md
    ├── references/linkage.json
    └── scripts/pms.py
```
