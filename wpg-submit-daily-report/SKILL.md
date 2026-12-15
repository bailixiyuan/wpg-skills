---
name: wpg-submit-daily-report
description: 登录 WPG PMS 工时日报系统（OA 单点登录到 pms.shwpg.com），动态获取日报模板与工时类型，并按业务规则用纯接口保存草稿或正式提交工时日报（含任务负责人、项目经理联动取值、交付类型判断）。当用户说"填工时/写工时/保存日报/提交工时日报/工时日报/登录 PMS 工时"时使用。不要用于 Jira 工单或 OA 其他系统。
---

# WPG 工时日报（PMS）

PMS 没有独立账号，统一用 OA 账号（工号）+ OA 密码，经 OA 单点切换进入 PMS。

脚本只用 Python 标准库（AES 为内置实现），无第三方依赖，解压即可运行。

## 前置：登录检查

凭据读取 `~/.cache/wpg-pms.json`（OA 账号 + 密码，仅保存在本机）。该路径在命令沙箱可写范围内，登录全程不需要额外审批。

**每次开始任务前先检查登录状态**：

```powershell
python "$env:USERPROFILE\.trae-cn\skills\wpg-submit-daily-report\scripts\pms.py" status
```

- 输出 `LOGGED_IN <账号>`：直接继续。
- 输出 `NOT_LOGGED_IN ...`：运行 `login`，会自动弹出登录窗口（`http://127.0.0.1:<随机端口>/<随机路径>`），用户填 OA 工号和密码并提交，页面显示「登录成功」即完成，不需要敲任何命令行参数：
  ```powershell
  python "$env:USERPROFILE\.trae-cn\skills\wpg-submit-daily-report\scripts\pms.py" login
  ```
  脚本阻塞等待网页提交（最长 5 分钟），账号密码验证通过后才写入凭据。
- 登录窗口没自动弹出时，把脚本输出的地址发给用户手动打开。
- AI 不要代写密码，不要把密码放进命令行或环境变量，也不要把密码写进任何仓库文件。
- 密码失效时重跑 `login` 覆盖即可。

## 会话

脚本中的 `session()` 返回 `(账号, opener)`，后续工时接口直接用 `api(opener, 方法, 路径)` 调用；`ticket_url()` 生成 OA 单点 URL，用于浏览器兜底登录。

## 填报业务规则（用户确认，必须遵守）

- **四个值必须来自真实下拉**：日报模板、工时类型、所属项目、所属任务都必须用接口取到 `optionId` + 名称后再用，不能把用户口述文字直接拼进请求。
- **用户口述的项目/任务/交付类型/软件产品一律以系统下拉为准**：先按名称搜项目，列出全部候选（常见多个近似名称）让用户确认；再用确认后的项目查该项目下的任务下拉、软件产品下拉，把真实候选列给用户选。用户说的名称对不上、或不在该项目下拉里时，停止并告知，不得自行匹配、不得套用其他项目或其他日期的选择。
- **项目下拉常有多个近似项**（例如“新乡”会命中多个项目），必须全部列出让用户选，不能默认取第一个。
- 用户给的说法不明确（简称、同名、多个候选、搜不到）时，一定反问“是下拉里的哪一个”，并列出候选让用户选；不要自己挑一个。
- 提交时只提交下拉里取到的 `optionId`，名称仅用于展示和核对。
- 日期默认当天，允许用户指定。
- 模板默认「交付&研发&产品日报」；其他模板先问用户。
- 工时类型默认「项目工时」；不确定就问。
- 所属项目、所属任务必须由用户提供；没给就停下来问，不要猜。
- 单日总工时**不能超过 8 小时**（按实际填，通常填满 8h），保存前必须校验所有明细行工时之和 ≤ 8；超过就拆到其他日期或让用户确认调整。不要只填一条，拆成多条，每条不少于 2 小时（如 4+4、2+3+3）。
- 项目日报行的必填：工时类型、所属任务、工时（小时）、今日完成情况；任务负责人、项目经理在界面上只读，但保存时必须由联动接口算出并随行提交。
- 交付类型 `1329384586826678274`（dataKey `jflx`）**由项目信息判断，系统不会自动带出**。判断依据是项目卡片「基本信息」的 `SAP项目类型`、`合同产品类型`、`解决方案类型`、`项目性质`：
  - **需要填**：`SAP项目类型=JF` 且 `合同产品类型` 有值（纯软件 / 软硬件集成 / 纯硬件）的交付类项目。
  - **不需要填**：`YF` 的研发/运维项目，或 `合同产品类型` 与 `解决方案类型` 都为空的内部项目。
  - **选哪个**按 `解决方案类型` 与实际交付内容映射：水务管网管理→管网软件交付；产销差及漏损控制→漏损软件交付；供水调度/二供信息化→供水软件交付；水厂项目+纯软件→水厂软件交付；智慧水务营销客服→营收软件交付；IOT/IT/公共/大数据及应用整合→数智软件交付；纯硬件为主→通用硬件交付（水厂项目→水厂硬件交付）；项目管理类→项目管理。
  - 解决方案与项目名冲突或拿不准时**必须问用户**，不能硬套，也不能默认留空。
- 交付类型选项固定 9 个，`optionId` 用选项的 `valueKey`：0 通用硬件交付、1 水厂硬件交付、2 供水软件交付、3 水厂软件交付、4 漏损软件交付、5 管网软件交付、6 营收软件交付、7 数智软件交付、8 项目管理。写入格式同其他下拉：`content` + `dataOptions:[{optionId,content}]`。
- 软件产品 `1329384586826678277`（dataKey `rjcp`）是关联浏览字段（`customBrowser_software_product`），带 `required-afterFields`：选好所属项目 + 交付类型后即必填。是否该填**由项目信息判断**，不看历史日报：
  - `合同产品类型` 为 `纯软件` 或 `软硬件集成` → 该项目有软件，**必须填**；`纯硬件` 或为空 → 可不填。
  - 需要填时必须先按「软件产品关联浏览」查该项目可选项：用户没明确指定 → **停下来问用户选哪个**；查询返回空 → **也要问用户**（告知系统下拉为空，请给产品名称），不得留空交差，不得编造产品名。
  - 不需要填的项目留空，并在结果里说明依据（合同产品类型=纯硬件/空）。
- 硬件产品交付分类 `1329384586826678276`（dataKey `yjcpjffl`）是普通下拉，非必填，按实际交付硬件选择；不确定就问。
- 不同模板/项目展开的表不同，必填字段也不同；提交前按当前模板对应的明细表校验。
- 明日工作计划必填：`具体任务`（`1183252885827264516`）和 `预期目标`（`1183252885827264517`）**两个字段都是必填**，每行都要有值，不能留空；任一项没给就停下来问用户，不得省略或编造。**存草稿前同样必须先问**，不能以“只是草稿、以后再补”为由留空保存。AI 自己拟的建议值（哪怕用户说“按上面的内容填”）也必须先得到用户明确确认才能写入，不得自行套用。
- 有些字段只能从下拉（项目、任务、交付类型、软件产品、工时类型等）里选，取值必须来自真实选项；不知道填什么、或有多个候选、或下拉为空时，**询问用户，不要猜**。任何必填信息缺失都要询问用户，不得编造。
- **默认且必须的第一步是存草稿**：存草稿前必须把所有必填项（含明日工作计划的 `具体任务`、`预期目标`）收齐，缺任何必填项先问用户，不得先存一份残缺草稿再回头补。保存为草稿并返回预览链接 `https://pms.shwpg.com/blog/link/1161175607232020483/workflow/flowpage/view/<requestId>`，然后询问用户是否提交。任何情况下都先存草稿，没存草稿不得提交。
- 只有用户明确说“提交”后才执行 `flow/submit`，直接提交已保存的草稿，不要重新保存。用户没明确要求提交时，只存草稿并等待确认，**严禁自行提交**；用户一开始就说“提交”时，也先存草稿再提交。
- 不要擅自修改或删除已有业务数据。

### 模板对应的明细表与必填项

| 模板/表 | 明细表 subFormId | 必填字段（下拉选项） |
| --- | --- | --- |
| 项目日报 | `1138700103590461444` | 工时类型、所属任务（运行期）、工时（小时）、今日完成情况、任务负责人、项目经理 |
| 明日工作计划 | `1183252885827264514` | 具体任务、预期目标 |
| 运维产品服务日报 | `1183253646162305026` | 所属项目、服务内容（巡检/保养/维修/用户培训/参数调优/其他）、是否完成（是/否）、是否计划内（是/否）、是否存在问题（是/否）、实际工时投入（小时） |
| 明日工作计划（运维产品） | `1183255763556016129` | 所属项目、服务内容（巡检/保养/计划性维修/故障性维修/客户培训/性能调优/其他）、预计工时投入（小时） |
| 运维客户服务日报 | `1183256296090017801` | 客户、服务内容（服务汇报/问题处理/商机沟通/合同落地/回款沟通/其他）、内容描述、是否完成、是否计划内、是否遗留、实际工时投入（小时） |
| 明日工作计划（运维客户） | `1183261007669141506` | 客户、服务内容（同上）、内容描述、预计工时投入（小时） |
| 运维技术支持日报 | `1183261682004172805` | 事项、服务内容（问题解决/技术支持/总结沉淀/规范编写/其他）、内容描述、是否完成、是否计划内、是否阻滞、实际工时投入（小时） |
| 明日工作计划（运维技术） | `1183264400609419268` | 事项、服务内容（同上）、内容描述、预计工时投入（小时） |

## 工时入口与表单标识

- 工时日报创建页：`/blog/link/1161175607232020483/workflow/flowpage/create/1138700082132402258?workflowId=1138700082132402258&isCreate=1`
- 表单标识：页面 formId `1138700082132402179`；workflowId `1329383749484216324`、nodeId `1329383749484216350`。保存用 `layoutId=1329383758065762324`（`getFormLayout` 返回的 `1329383758065762310` 不是保存用的 layoutId）。

### 字段清单

主表：

| 字段 id | 名称 | 说明 |
| --- | --- | --- |
| `REQ_REQUEST_NAME` | 流程标题 | 系统生成，格式「<填写人> - <填写日期> -日报」 |
| `1138700094966972419` | 填写日期 | `年-月-日` |
| `1138700094966972418` | 填写人 | 界面只读，但纯接口保存时必须显式写入，否则提交后附加操作报「操作者不存在」 |
| `1183245696194617344` | 日报模板 | 必填，选项见下 |
| `1183270912006332416` | 思考及其他事项 | |
| `1183245696194617345` | 思考与总结 | |
| `1183245696194617347` | 需要支持事项 | |
| `1183245696194617348` | 其他想法 | |
| `1158026562960285709` | 附件上传 | |
| `1183296853491359744` | 填写规范要求 | |
| `1157618841765208099` | 部门 | |

明细表 `1138700103590461444`「项目日报」（必填）：

| 字段 id | 名称 | 说明 |
| --- | --- | --- |
| `1138700103590461445` | 工时类型 | 必填，选项见下 |
| `1151732988461449218` | 所属项目 | 弹窗选择；选「项目工时」时必填 |
| `1225539999980265473` | 商机项目 | |
| `1329384586826678274` | 交付类型 | 只读，按项目信息判断后写入 |
| `1329384586826678276` | 硬件产品交付分类 | |
| `1329384586826678277` | 软件产品 | |
| `1152471959062774334` | 所属任务 | 弹窗选择；选「项目工时」时必填 |
| `1138700558756331523` | 工时（小时） | 必填 |
| `1157968198691643392` | 今日完成情况 | 必填，多行文本 |
| `1183272320512335873` | 未完成原因分析 | |
| `1183272320512335874` | 遇到问题及措施 | |
| `1159493912797282305` | SAP项目类型 | 联动带出 |
| `1157265095457693707` | 任务负责人 | 必填，只读，联动带出 |
| `1157265095457693708` | 项目经理 | 必填，只读，联动带出 |
| `1157293334649561091` | 大区交付总监 | |

明细行输入框的 name 形如 `<fieldId>_<fieldId>_<rowId>`；行内字段用同一明细表行号关联。

### 下拉选项来源（动态获取，不要写死）

模板和工时类型后续都可能调整，必须每次现取：

- 日报模板（字段 `1183245696194617344`）：`POST /api/workflow/core/form/core/getFormLayout?formId=1138700082132402179`，请求体 `{"formId":"1138700082132402179","module":"workflow","terminalType":"PC"}`，取该 fieldId 的 `options[].name`。
- 工时类型（明细字段 `1138700103590461445`）：`POST /api/form/datasources/queryDataDetailsByDetails/1138702066264686600`，请求体 `{"detailsLevel":"1","templateId":"1138702066264686600"}`，取 `templateDetailsList[].name`。

直接运行：

```powershell
python "$env:USERPROFILE\.trae-cn\skills\wpg-submit-daily-report\scripts\pms.py" templates
```

输出 `日报模板: ...` 与 `工时类型: ...` 两行，不要在前端或其他地方另存副本。

工时类型的 `optionId` 与名称：1 项目工时、2 售前工时、3 公共、4 节假日值班、5 管理工时、6 表计工时、7 技术支持。

## 所属项目 / 所属任务搜索

所属项目 `1151732988461449218`、所属任务 `1152471959062774334` 是 EBuilder 字段（`appId=1020021532740116481`，表单分别为「项目基础」「任务基础」），按关键字纯接口搜索：

- `POST /api/ebuilder/form/common/browser/complete/ebuilder`
- 请求体：
  - `browserMultiple:false`、`newly:1`、`searchValue:"<关键字>"`、`openScroll:true`
  - `controlId` 与 `formParam.fieldId` 都传字段 id（项目或任务）
  - `businessId` 传 workflowId `1329383749484216324`
  - `formParam` 为 JSON 字符串：`{formId:"1138700082132402179",layoutId:"1329383758065762324",fieldId:"<字段id>",filterItems:[],module:"workflow",dataDetails:[],templateId:""}`
  - 项目搜索时 `dataDetails:[]`、`variableMap:{}`；**任务搜索必须带已选项目**，否则返回的是全局任务（97 条），不是该项目任务：
    - `formParam.dataDetails`：`[{"formField":{"id":"1151732988461449218"},"dataOptions":[{"optionId":"<项目id>","content":"<项目名>"}]}]`（formData 写法）
    - `variableMap`：`{"1151732988461449218":[{"id":"<项目id>","name":"<项目名>"}]}`
  - **不要用 `dataList`/`optionList` 写法传项目上下文**，服务端不认，仍会返回全局任务列表。
- 返回 `data.data[]`，每项含 `id`、`name`、`ebObjId`；`id` 就是写明细时要用的 optionId。
- `associate/ebuilder`（列表接口）在 `variableMap` 为空时返回空，查数据统一用 `complete`。
- **必须先选定项目，再用该项目查任务下拉并取 `searchValue` 为空时的列表**，那才是该项目可选的任务。
- **任务搜索框是全局搜索**：输入关键词会匹配所有项目的同名任务，不能用关键词搜索结果当作项目内任务。
- 项目下任务列表可能与用户说的不一致（可能只有 1 个或名称不同），必须把该项目真实任务候选全部列给用户选；用户说的任务不在其中时停下来告知，不要跨项目套用同名任务。

## 任务负责人 / 项目经理联动

`1157265095457693707`（任务负责人）、`1157265095457693708`（项目经理）是必填只读字段，选择项目/任务后由联动接口算出：

- `POST /api/workflow/core/form/linkage/executeFdLinkage`
- 请求体模板见 `references/linkage.json`（含 32 项 `businessFields` 与两段 `runDataList`），外层必须包一层 `executeParam`：`{"executeParam":{formId,module:"workflow",dataId,customParam:{},businessFields,moduleDataList:[],dataList,runDataList,employeeId},"employeeId":...}`；直接平铺会报 `linkageParam is null`。
- 项目段只传项目行（`dataList` 中带所属项目 `optionList`）返回**项目经理**；任务段只传任务行（`dataList` 仅含任务字段 + `optionList`）返回**任务负责人**。两段要分开调用、各自只带自己的 runDataList，合并传会在任务负责人处返回空。
- 结果在 `data.linkageDataList[].dataOptions`。
- 保存时必须把这两个字段按 `dataOptions` 写入明细行，否则草稿缺值；任务负责人联动为空时停止保存并排查任务是否属于该项目。
- 同时必须写入项目联动返回的 `SAP项目类型`（`1159493912797282305`，文本，如 `JF`）。缺这一项提交会报「无符合条件的出口」（1200372）：`项目工时`/`表计工时` 的出口要求 `SAP项目类型 ∈ JF/YF/GG` 或项目编码包含 `KJHT`，该值不会由保存接口自动带出。

## 软件产品关联浏览

字段带 `required-afterFields`：选好「所属项目」和「交付类型」后变为必填（合同产品类型=纯软件/软硬件集成时必须填）。

- **列表用 data 接口**（放大镜弹窗同款），`complete` 接口对软件产品返回空，不能用：
  `POST /api/bcw/common/browser/data/customBrowser_software_product`
  请求体：`browserMultiple:false`、`pageSize:50`、`current:1`、
  `formDatas:{"delivery_type":[{"delivery_type":"<交付类型optionId>"}],"project":[{"project":"<项目id>"}]}`、
  `quickSearchDatas:{}`、`type:"and"`、
  `formParam`（JSON 字符串，含 `dataDetails`：所属项目 + 交付类型两行）、
  `controlId:"1329384586826678277"`、`businessId:"1329383749484216324"`、
  `variableMap`：`{"1329384586826678274":[{"id":<交付类型optionId>,"name":...}],"1151732988461449218":[{"id":<项目id>,"name":...}]}`。
- 返回 `data.data[]`，`id`/`name` 都是产品名称（如「DS威派格供水管网地理信息软件」）；`count` 接口恒返回 0，忽略。
- 软件产品可选项**随「项目 + 交付类型」变化**：交付类型没定就不能查产品，换项目/换交付类型必须重查，不能沿用其他项目或上次的结果。
- 有可选项而用户没明确指定 → **停下来问用户选哪个**；返回空才说明该项目无产品可选。
- 返回内容不是正常产品名（如 `["0"]`、纯数字、空值）视为无有效产品，不得直接写入；应提示用户并让其确认交付类型或产品，必要时换交付类型再查。
- 写入明细行：`{formField:{id:"1329384586826678277"},content:<名称>,dataOptions:[{optionId:<id>,content:<名称>}]}`，两行都要写。

## 填报标准流程（按顺序执行）

1. **确认信息**：日期（默认当天）、模板（默认「交付&研发&产品日报」）、每行工时与内容、明日工作计划、**交付类型**、**软件产品**。缺任何必填项先问用户，不得编造；用户没提供交付类型或规则判断不了时，列出 9 个选项让其确认。
2. **取动态选项**：`pms.py templates` 取模板与工时类型；按所选模板确定明细表 subFormId。
3. **确定项目与任务**：先用 `complete/ebuilder` 搜所属项目，把命中的全部项目候选列给用户确认（不要默认取第一个，也不要沿用手工记忆里的项目）；再以确认后的项目为上下文查任务下拉（`searchValue` 为空，dataDetails 用 formData 写法），把该项目真实任务候选列给用户选。用户说的项目/任务对不上或不在下拉里就停下来问。
4. **联动取负责人 + 判断交付类型**：`executeFdLinkage` 分两段跑（项目段→项目经理、任务段→任务负责人），每个明细行都要带负责人。交付类型按项目信息规则判断后仍要**列出 9 个选项让用户确认**（尤其项目名与映射冲突、或用户没提及时），不得沿用其他项目/上次的选择。再按 `合同产品类型`（纯软件/软硬件集成）判断软件产品是否必填，必填就按「软件产品关联浏览」用该项目+确认后的交付类型查列表，把真实候选列给用户选，两行都写。
5. **保存表单**：当天已有草稿时**先在原草稿上更新**（见「修改已有同日草稿」），没有再用 `saveFormData`（`isCreate:1` 新建，`dataStatus:"temporary"`），拿回 `data.id` / `logDate`。
6. **创建流程草稿**：`flow/create`，customParam 平铺 + `dataId` + `recordId` + `saveFormTime`；只有新建时才调，更新已有草稿不调。务必打印**顶层** `requestId`。
7. **校验**：`loadBaseParam`（`isCreate:0` + `requestId`）确认 `isDraft=true`、`userCurrentNodeName=发起节点`。
8. **存草稿（默认到此为止）**：保存草稿并给出预览链接，然后询问是否提交；只有用户明确确认后才执行 `flow/submit`。提交前按「提交前自检」核对。

**关键约束**：

- **同一天只保留一份草稿**。改内容时先在原草稿上更新：`loadBaseParam`（`isCreate:0` + `requestId`）取 `auth*` 参数，再调 `saveFormData`，`customParam.isCreate=false`、`customParam.requestId` 传原单号、`formData.id` 传原 `dataId`，其余结构同新建（实测返回 200 并能正常保存）。只有更新失败时才删除旧草稿（`flow/delete`）后新建，禁止让同日草稿堆成多份。
- 首次创建仍用 `isCreate:1`：`loadBaseParam(isCreate:1)` 分配的 `requestId` 与随后 `saveFormData` 返回的 `dataId` 紧邻（`dataId = requestId + 1`），`flow/create` 会返回同一个 `requestId`；务必打印 `flow/create` **顶层**的 `requestId`（不在 `data` 里），否则拿不到预览链接。
- `dataDetails` 不要传 `REQ_REQUEST_NAME`（字符串 id 触发 JSON parse error），标题由服务端生成。
- 明细行 `dataIndex` 从 1 开始，文本/下拉/多行文本条目结构不同，见「保存草稿」。

## 保存草稿

1. `POST /api/workflow/core/flowPage/loadBaseParam`，请求体 `{"workflowId":"1329383749484216324","isCreate":1}`；从 `data.commonParam` 取 `requestId`、`userCurrentNodeId`、`authStr`、`authSignatureStr`、`identityId`、`actualIdentityUserId`。
2. `POST /api/workflow/core/form/core/saveFormData?formId=1138700082132402179`，请求体：
   - `module:"workflow"`、`employeeId`
   - `formData`：`dataDetails`、`dataStatus:"temporary"`、`form:{id:formId}`、`formLayout:{id:"1329383758065762324"}`、`client:"pc"`、`spentTime:0`
   - `customParam`：`isCreate`、`requestId`、`isTest`、`nodeId`、`workflowId`、`type:23`、`authStr`、`authSignatureStr`、`identityId`、`identityType:0`
   - `dataDetails` 条目：文本 `{formField:{id},content}`；下拉/EBuilder `{formField:{id},dataOptions:[{optionId,content}]}`；多行文本 `{dataText:{content,richContent}}`；明细行再加 `subForm:{id}` 与 `dataIndex`（行号从 1 开始）
   - 每个项目日报明细行必须带任务负责人、项目经理的 `dataOptions`
   - 每个项目日报明细行必须带项目联动得到的 `SAP项目类型`（文本，如 `JF`）
   - 不要传 `REQ_REQUEST_NAME`
3. `POST /api/workflow/core/flow/create`，请求体为 customParam 字段平铺，另加 `dataId`（saveFormData 返回的 `data.id`）、`recordId`、`saveFormTime`（返回的 `logDate`）。成功返回 `requestId`、`requestName`、`resultType`。
4. 校验：`loadBaseParam` 带 `requestId`、`isCreate:0`，`commonParam.isDraft=true`、`userCurrentNodeName=发起节点`。

### 修改已有同日草稿（优先走这条）

用户改内容、换项目时不要新建草稿，直接在当天原草稿上覆盖：

1. `loadBaseParam`（`{"workflowId":"1329383749484216324","isCreate":0,"requestId":"<原单号>"}`）取 `userCurrentNodeId`、`authStr`、`authSignatureStr`、`identityId`。
2. `saveFormData`，请求结构与新建一致，只改三处：`formData.id` 传原 `dataId`、`customParam.isCreate=false`、`customParam.requestId` 传原单号。实测返回 200 且数据正常覆盖。
3. 更新后不要再调 `flow/create`，预览链接仍是原 `requestId`。
4. 更新报错或单号已失效时，才 `flow/delete` 旧草稿再按新建流程重建，**删完立即建好**，不能让同日草稿堆成多份。
5. 想覆盖同一草稿内的明细行，直接整表重传全部 `dataDetails`（原行数据可先用 `getFormDataAndLayout`（`formId` + `module:"workflow"` + `dataId`）读回核对），不要只传改动字段。

## 删除

`POST /api/workflow/core/flow/delete?<query>`，参数放 **query string**：`requestIds`、`requestId`、`workflowId`、`nodeId`、`authStr`、`authSignatureStr`、`identityId`、`identityType:0`、`deleteType:0`、`isMonitor:false`、`isValideSubReq:true`、`requestLevel:0`、`secLevel:0`、`secValidity`、`needWfBack:true`、`confirmSecondSubmit:false`、`isCreate:0`。

- 身份参数从 `loadBaseParam`（isCreate:0 + requestId）取。
- 校验只能用 `loadBaseParam` 返回的 `authInfo.isDelete` / `verifyRight:"REQUEST_DELETED"` 或草稿列表；删除后 `getFormDataAndLayout` 仍可能读到表单快照，不能拿它判断是否删除。
- `authInfo.isDelete=false` 时接口通常删不了（常见于已提交/被锁的记录）；但自己的未提交草稿仍可能删除成功（实测 `isDelete=false` 也返回 `SUCCESS_CLOSE_CURRENT_PAGE`），先试接口，失败再打开 `https://pms.shwpg.com/blog/link/1161175607232020483/workflow/flowpage/view/<requestId>`，点「删除」并在「信息确认」弹窗点确定。
- **删除流程请求不会清掉当天已保存/已提交的工时数据**。同一天同一项目要重新提交时，先查当天日报确认没有记录；否则新草稿必报「节点字段校验规则不合规」（1200365）。
- 删除不可逆，只能删自己创建的测试草稿或用户明确要求删除的记录。**删除仅用于「改不动原草稿」或用户要求重建**，删完必须立刻新建一份，保证同一天只有一份草稿。

### 同日多份草稿的复盘（必须避免）

- 症状：同一天出现 3 份「<填写人> - <日期> -日报」草稿。
- 原因：`flow/create` 的单号在响应**顶层**（`{"status":true,"requestId":"..."}`），不在 `data` 里；只读 `data.requestId` 会拿到空值，误判创建失败后重试，每重试一次多一份草稿。
- 正确做法：`flow/create` 后先取 `data.requestId or 顶层 requestId` 再判断结果；失败重试时**先删旧草稿**再新建；改内容一律走「修改已有同日草稿」，不新建。

### 查询草稿列表（清理多份草稿用）

`POST /api/workflow/list/data/getDraftListData`（实测可用，普通用户权限即可）：

```json
{"params":{"cusMenuId":"1161175607232020483","outType":3,"dimension":"draft","workflowId":"1329383749484216324"},"searchParams":{"formDatas":{},"quickSearchDatas":{},"type":"and","initSearch":true},"sortParams":[]}
```

返回 `data.data[]`，每条含 `requestId`、`requestname`、`firstViewDateTime`（数组，如 `[2026,12,15,17,15,4]`）。按 `firstViewDateTime` 找同一天的多份草稿，保留最新一条，其余用 `flow/delete` 删掉。注意别误删其他日期的历史草稿。


## 提交前自检

Web 端的校验弹窗来自服务端节点字段规则，共 7 条：项目/运维产品/运维客户/运维技术「同日重复工时」（不通过即阻断）、「填写日期确认」（仅提醒）、「工时等于 0」（阻断）、「工时不足 8 小时」（仅提醒）。对应接口 `getConformanceSetByVerification` + `verifyNodeFieldByList` 只返回整体 true/false，不带缺失字段明细，**不要依赖它判断缺什么**。

提交前必须本地逐项自检，并把结果列给用户：

1. 必填字段是否齐全：按模板对应的明细表核对（项目日报：工时类型、所属项目、所属任务、工时、今日完成情况、任务负责人、项目经理、SAP项目类型；明日计划：具体任务、预期目标）。
2. 每行工时 > 0。
3. 合计工时 = 8（不足 8 提醒用户，超过 8 直接拦下）。
4. 同一填写日期 + 同一项目是否已有工时数据（查我的日报）；有则先处理旧数据，不要硬提交。
5. 所属任务必须属于所选项目（来自项目上下文的任务下拉）。

自检不通过时说明缺什么、错什么，等用户确认后再提交；不要提交失败后才反馈。

## 提交

**默认只存草稿**。严禁在排错、验证、演示或用户未明确要求时调用提交接口：`flow/submit` 是真实提交，会先保存并生成当日工时数据；即使返回校验失败，也可能已经留下工时记录，导致后续新草稿提交报「节点字段校验规则不合规」（1200365）。诊断提交问题只用只读接口（`loadBaseParam`、`getFormDataAndLayout`、`getFormLayout`），只有用户明确确认后才能提交。

`POST /api/workflow/core/flow/submit?requestId=<id>`，请求体是 `loadBaseParam` 返回的 `commonParam` 平铺后加 `clientType:1`（不要额外造字段）。

**提交前必须补齐填写人**：主表字段 `1138700094966972418`「填写人」不会自动写入，缺了节点校验能过，但提交后的附加操作「日报内容插入任务评论」会报 `操作者不存在，操作者ID：`。写入格式：

```json
{"formField": {"id": "1138700094966972418"}, "content": "陈豪",
 "dataOptions": [{"optionId": "1142066606270261224", "content": "陈豪"}]}
```

成功返回 `status:true`、`resultType:"SUCCESS_READ_PATH_CONFIG"`、`canFlowToNextNode:true` 与 `nextNodeInfoList`；无需再调额外接口，`loadBaseParam(isCreate:0)` 可见 `isDraft=false` 且节点已流转（工时日报下一节点为「任务负责人审批」）。

- 「节点字段校验规则不合规，流程提交失败」（1200365）：同一 `填写日期` 已存在该项目工时数据会触发。先查当天日报确认是否已有提交记录（含之前误提交或提交失败留下的记录），让用户确认保留还是撤回；确认没有数据后再重试，不要直接重建草稿反复提交。与交付类型、填写人无关。
- 纯接口提交成功后，草稿页的删除权限会变成 false（服务端锁），只能在表单页操作。

## 查询我的日报（只读）

`POST /api/blog/query/blogs`，请求体：

```json
{"pageNo":1,"blogType":"my","timezoneOffset":-8,"pageSize":15,
 "filter":{"userType":"allNormalUser"},"date":"YYYY-MM-DD"}
```

返回 `blogList` 按天分组（每天一个对象，含 `date`、`week`、`haveSysWorkRecord`）。某天对象里有 `blog` 字段即已填，没有 `blog` 字段表示当天未填。
