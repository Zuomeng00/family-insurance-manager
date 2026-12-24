# 家庭保险整理工具

一个**本地优先、可一条命令容器化**的家庭保单整理与统计工具。用于集中登记家庭成员与保单，
自动计算年化保费、缴费进度、近 60 天待缴清单，并以看板 / 饼图 / 柱状图直观呈现。

- **技术栈**：Python 3.13 / FastAPI + SQLAlchemy 2.x + Pydantic v2 + SQLite；
  前端为**原生 HTML + ES Module + 原生 CSS（无构建步骤、零外部依赖）**，由 FastAPI 同源托管。
- **数据存储**：单文件 SQLite（默认 `./data/insurance.db`），金额以整数「分」存储，杜绝浮点误差。

---

## 一、功能概览

> 以下截图均使用**虚构演示数据**（张伟一家 4 人 / 7 张保单），与任何真实保单无关。

**总览看板** — 6 个统计口径、成员与险种分布、待缴清单、逾期补缴入口

![总览看板](docs/screenshots/demo/dashboard.png)

**保单列表** — 筛选、搜索、缴费进度、行内操作、底部汇总

![保单列表](docs/screenshots/demo/policies.png)

**家庭成员** — 按关系排序、年化保费、已有保障类型、统计状态

![家庭成员](docs/screenshots/demo/members.png)

**设置** — 访问密码（v1.9）+ 企业微信机器人，保险快到期 / 该缴费时每天提醒一次

![设置](docs/screenshots/demo/settings.png)

**访问密码登录页** — 开启后打开网址先输密码，输错有提示、连错会限速

![登录页](docs/screenshots/demo/login.png)

**保单托管报告（v1.10）** — 一份能直接拿给人看的家庭保障检视报告：成员 × 保障矩阵、
缺口测算、逐人分析、交费计划；数据实时聚合，可导出 Word 或打印成 PDF

![保单托管报告](docs/screenshots/demo/report.png)

**保障责任录入（v1.10）** — 把「重疾 100%、中症 60%×2、轻症 30%×3」拆成一条条，
报告的缺口分析才算得准；按险种一键套模板

![保障责任录入](docs/screenshots/demo/coverage.png)

**保单收件箱（v1.11）** — 把保单 PDF 丢进 NAS 文件夹，自动识别出公司 / 产品 / 保费 / 保额 / 日期，
左边对着原图核对，右边改一改点保存，PDF 自动挂成附件

![保单收件箱](docs/screenshots/demo/inbox.png)

### 能力清单

| 模块 | 能力 |
|---|---|
| 总览看板 | 年度总保费、近 60 天待缴（金额 / 笔数）、保单总数、在保人数；成员保费分布（饼图，可切换被保人 / 投保人）、险种保费分布（柱状图）、近 60 天待缴清单（含合计） |
| 保单列表 | 完整字段表格、缴费进度条、被保人 / 险种 / 状态 / 缴费方式筛选 + 关键词搜索、底部汇总、行内编辑 / 删除 |
| 家庭成员 | 成员增删改查、按关系排序、删除被引用成员时给出明确提示 |
| 售后信息 | 每张保单可记录服务顾问（姓名 / 电话 / 微信 / 邮箱）、保险公司联系电话、投保渠道（名称 / 电话）；填写时有「常用值」历史提示 |
| 批量编辑 | 列表多选后一次性更新售后信息，**只覆盖显式填写的字段**（留空 = 不改，另可显式「设为空」） |
| 电子保单 PDF | 上传 / 在线查看 / 下载 / 删除 PDF 附件，随保单归档；单文件 ≤20MB、每张保单 ≤10 个 |
| 消息提醒 | **企业微信机器人**每日推送一条汇总消息（纯文本，**微信里也能直接看**）：保障即将到期（可设提前天数）+ 缴费临近 / 已逾期；可自定义发送时间，当天只发一次 |
| 保障责任 | 每张保单可按条款录入责任明细（类别 / 比例 / 金额 / 次数 / 免赔额 / 备注），**按险种一键套模板**；重疾、身故、意外可加总为给付型保额，医疗限额单列 |
| 保单收件箱 | 往 NAS 文件夹丢 PDF → 自动扫描 + 识别（文字层 / OCR）→ 网页里带预填表单出现 → 核对后一键建档并挂附件；不改动原文件，同一份只入队一次 |
| 保单托管报告 | 九章完整报告：保障总览矩阵、缺口分析（结构 + 额度）、诊断小结、成员逐人、保费分布、保单汇总、12 个月交费计划、行动清单、测算口径；**每次打开实时聚合**，可导出 Word / 打印 PDF |
| 访问密码 | 可选开启：打开网址先输密码；密码 PBKDF2 加盐哈希存储、登录态为 HttpOnly Cookie（30 天）、登错 5 次限速 5 分钟；**默认关闭**，忘了密码可用环境变量兜底 |
| 计算口径 | 年化保费、总缴费期数、已缴期数、累计已缴、剩余期数、是否缴清、缴费进度、是否在保、下次缴费日 |

---

## 二、本地运行（推荐用于日常使用）

### 环境要求
- Python **3.12+**（本项目在 3.13 上开发与验证）。

### 一键启动

- **Windows**：双击 `start.bat`
- **macOS / Linux**：

  ```bash
  ./start.sh
  ```

脚本会自动完成「创建虚拟环境 → 安装依赖 → 启动服务」。启动后浏览器访问：

```
http://127.0.0.1:8000
```

### 手动启动（分步）

```bash
# 1. 创建并激活虚拟环境
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# 2. 安装依赖
pip install -r requirements.txt
pip install --no-deps -r requirements-ocr.txt   # OCR 引擎（v1.11；--no-deps 的原因见该文件注释）

# 3. 启动服务（默认端口 8000，可用 PORT 覆盖）
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `DB_PATH` | `./data/insurance.db` | SQLite 数据库文件路径（首次启动自动建表） |
| `PORT` | `8000` | 监听端口 |
| `STATIC_DIR` | `static` | 前端静态资源目录 |
| `ATTACHMENTS_DIR` | `./data/attachments` | 电子保单 PDF 落盘目录（默认与数据库同源在 `./data/` 下） |
| `MAX_ATTACHMENT_SIZE` | `20971520`（20MB） | 单个附件大小上限（字节） |
| `MAX_ATTACHMENTS_PER_POLICY` | `10` | 单张保单附件数量上限 |
| `NOTIFICATION_SCHEDULER` | `true` | 是否启用「每日提醒」后台任务（关掉后仍可手动发测试） |
| `AUTH_SESSION_DAYS` | `30` | 访问密码登录有效期（天） |
| `AUTH_DISABLED` | `false` | 设为 `true` 时**强制忽略**访问密码——忘了密码就用它进门 |
| `INBOX_DIR` | `./inbox` | 保单收件箱扫描的文件夹（v1.11，详见第六章） |
| `INBOX_SCHEDULER` / `INBOX_SCAN_SECONDS` | `true` / `60` | 后台是否定时扫描 / 扫描间隔（秒） |
| `REPORT_AUTO` / `REPORT_DIR` / `REPORT_AUTO_SECONDS` | `true` / `./data/reports` / `300` | 自动出报告开关 / 输出目录 / 检查间隔（秒） |

> 例：临时用独立数据库与端口启动：`DB_PATH=./data/demo.db PORT=8123 uvicorn app.main:app`（Windows PowerShell 用 `$env:DB_PATH=...; $env:PORT=...`）。

---

## 三、到期提醒（企业微信机器人）

保险快到期、该缴费的时候，让它自己来找你——每天一条汇总消息推到微信。

### 1. 先拿到 Webhook 地址

企业微信 → 进入要接收提醒的群（建议单独拉一个只有自己的群）→ 右上角「…」→ 群机器人 → 添加机器人 → 起个名字 → **复制 Webhook 地址**（形如 `https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxxx`）。

### 2. 在工具里填上

打开「**通知设置**」→ 粘贴 Webhook → 打开「启用每日提醒」→ 设定两类提醒的提前天数与发送时间 → 保存。

- **保障即将到期**：距离保障结束还有 N 天时提醒；「终身」保单不会到期，不参与此类提醒。
- **缴费临近 / 已逾期**：下次缴费日在 N 天内、或已过缴费日却还没标记「已缴」时提醒（逾期超过 60 天不再重复提醒，避免变成噪音）。
- **每天最多一条汇总消息**，不逐单轰炸；当天只发一次，服务重启也不会重发。
- 消息是**纯文本**（`msgtype=text`）：企业微信和**微信**里都能直接看到内容。
  这一点是硬约束——企业微信的 `markdown` / 图文 / 文件类消息在微信里只会显示「暂不支持此消息类型」。
- 点「**立即发送测试**」可马上验证配置是否生效（会先保存当前表单，再发一条）。

### 3. 它是怎么"到点"的

应用启动时起一个常驻后台任务，每分钟判断一次「是否已到发送时间 + 今天是否已发过」。网络或配置异常只记日志，**不影响应用正常使用**。

> 只有当天确实存在待提醒项时才会发消息：既没有临近到期、也没有待缴时不会发空消息。
> 时间口径用**服务器本地时间**（容器内默认 `Asia/Shanghai`）。

### 安全与隐私

Webhook 里的 key 就是发消息的凭证，因此做了三层保护：

- 数据库里存完整地址，但**接口只回传 `key=****末4位`**，页面上永远看不到完整 key（把脱敏值原样提交会被后端拒绝，避免覆盖真实 key）；
- 后端只接受 `https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=...` 这一种地址，防止被配成任意 URL 去访问内网；
- 提醒消息只含产品名、公司、被保人姓名、金额与日期，**不含证件号、手机号等敏感信息**。

---

## 四、访问密码（v1.9）

默认**关闭**——从旧版本升上来不会突然被锁在门外。要开的时候：**设置 → 访问密码 → 设置密码 → 打开开关**（第一次开启会先要求设密码，不会出现「开了但没锁」）。

### 它保护什么

- 所有 `/api/*` **业务**接口：成员、保单、附件、统计、通知配置；
- 附件预览 / 下载链接同样受保护（登录 Cookie 随浏览器导航自动携带，不需要额外参数）。

不拦这些（故意的）：

| 不保护的对象 | 为什么 |
|---|---|
| `/api/health` | Docker `HEALTHCHECK` 要能探活，带上密码就没法用了 |
| `/api/meta/enums` | 只是下拉框的枚举字典，没有任何业务数据 |
| `/api/auth/*` | 登录本身不能要求先登录 |
| `index.html` / `css` / `js` | 静态文件里没有数据，登录页本身就是它的一部分 |

### 实现要点

| 项 | 做法 |
|---|---|
| 密码存储 | `hashlib.pbkdf2_hmac("sha256", …, 200000)` + 16 字节随机盐；库里只有 `pbkdf2_sha256$迭代次数$盐$哈希`，**没有明文** |
| 登录态 | HMAC-SHA256 签名的**无状态** token（`过期时间.密码版本.签名`），放 **HttpOnly** Cookie，默认 30 天；服务重启不掉线，也不用维护会话表 |
| 改密码 | 「密码版本」随密码哈希变化 → 已签发的 token 全部失效（等于「退出所有设备」），当前设备自动续签 |
| 防爆破 | 同一来源 5 分钟内错 5 次 → `429`，锁定期间即使密码正确也拒绝 |
| 新增依赖 | **零**。`hashlib` / `hmac` / `secrets` 都是标准库（和企业微信通知的取舍一致） |

### 忘了密码怎么办

两条路，**都不用改代码、不用重装**：

1. **临时跳过（推荐）**：在 `docker-compose.yml` 的 `environment` 里加一行 `AUTH_DISABLED=true` → 重启容器 → 直接进入 → 去设置页重设密码 → 删掉这行再重启。
   设置页会显示「当前由环境变量 AUTH_DISABLED 强制关闭」，不会让你以为密码坏了。
2. **清掉开关**：直接改库

   ```bash
   docker exec -it family-insurance-manager python -c "import sqlite3;c=sqlite3.connect('/app/data/insurance.db');c.execute(\"UPDATE app_settings SET value='false' WHERE key='auth.enabled'\");c.commit()"
   ```

### 几个说明

- **每台设备各自登录一次**（手机 / 平板 / 电脑各 30 天）；换浏览器、清 Cookie 都要重登。
- 关闭访问密码**不会删掉已保存的密码**，下次想开直接打开开关即可。
- http 直连的 NAS 也能用：Cookie 没有加 `Secure` 标记——加了就只在 https 下发送，表现为「密码明明对却一直要重登」。
- 这是「防家里人 / 防顺手翻一翻」的级别，不是堡垒机：http 下同网段抓包仍能看到明文。真要放到公网，请在前面套一层 HTTPS 反向代理。

---

## 五、保单托管报告（v1.10）

**保单列表 → 每行「责任」** 先录责任，**顶栏「保单托管报告」** 出报告。

### 报告长什么样

九章，A4 竖版，打印/导出约 10–12 页：

| 章节 | 内容 |
|---|---|
| 一 保障总览 | 5 张指标卡 + 成员 × 保障类别矩阵（重疾 / 医疗 / 意外 / 身故全残 / 年金 + 给付合计） |
| 二 保障缺口分析 | 3 个参数算额度缺口；结构缺口（谁没有重疾 / 医疗 / 意外）自动列出 |
| 三 诊断小结 | 把数字翻译成人话：覆盖情况、保费负担率、身故责任是否盖住负债、数据完整性 |
| 四 成员保障分析 | 逐人：已有什么、缺什么、每张保单的责任明细 |
| 五 保费分布 | 按投保人 / 按险种 / 12 个月支出节奏 + 保费负担率 |
| 六 保单汇总 | 全字段明细，未计入合计的保单灰显并标注原因 |
| 七 交费计划 | 未来 12 个月逐期待缴，含合计 |
| 八 行动清单 | 按优先级排序：已过期 → 30 天内到期 → 逾期 → 结构缺口 → 额度缺口 → 补录责任 |
| 九 测算口径与说明 | 口径、排除项、免责，白纸黑字写在报告里 |

### 为什么是「实时聚合」而不是生成存档

保单会新增、会到期、会退保，用户也会补录责任。所以 `/api/report` **每次请求现算**：

- 不建报告表、不缓存、不存快照；
- 顶部会显示「数据更新于 …」，数据一变，点「重新生成」立刻更新；
- 导出的 Word 与页面用的是**同一次聚合结果**，不会出现「页面已变、文档还是旧的」。

### 三个测算参数

设置一次即可，随时改：

| 参数 | 用来算什么 |
|---|---|
| 家庭年收入 | 重疾参考值（3 倍，不低于 30 万）、意外参考值（5 倍，不低于 50 万）、保费负担率（5%–15%） |
| 负债余额 | 寿险参考值 = 负债 + 5 × 年生活支出 |
| 年生活支出 | 同上 |

> 只填年收入也能出结论；不填就只做结构缺口，不会拿 0 当收入算出「你已经够了」。
> 参考值是行业通行经验值，**不是监管标准**，报告里也这么写。

### 口径（容易被问到的四件事）

1. **只有「生效中 / 已缴清」且在保障期内的保单**计入保障与保费。已退保、已失效、
   已过期（状态没改）都不计，并在报告里单独提示——过期还写「生效中」是最容易自欺的情况。
2. **医疗是报销限额，不参与「总保额」加总**。200 万 + 400 万 ≠ 600 万，取最大值。
3. **多被保人保单的保额记在主被保人名下**。夫妻共保的定寿，条款里各自保额常分列，
   一个字段还原不了；归主被保人 + 明确写「请核对本人份额」，好过虚构一个缺口。
4. **没录责任的保单按险种粗算**（重疾险的保额记作重疾保障……），并在封面和脚注提示补录。

### 导出

- **打印 / 存为 PDF**：浏览器原生打印（`Ctrl+P`），已排好 A4 分页——封面独占首页、
  每章另起一页、表格跨页重复表头；打印时工具条与按钮自动隐藏。
- **导出 Word**：`GET /api/report/export.docx`，蓝绿配色、页脚页码，9 个章节一张不缺。
  Word 由 `python-docx` 生成（本项目唯一一个非纯 Python 依赖，离线镜像里已带 wheel）。

### 自动出报告（新保单自动跑）

脚本 `scripts/report_auto.py`：**报告内容有变化就重新生成 Word，没变化就跳过**。

```bash
.venv/Scripts/python.exe scripts/report_auto.py              # 检查一次
.venv/Scripts/python.exe scripts/report_auto.py --watch 300  # 常驻，每 5 分钟查一次
.venv/Scripts/python.exe scripts/report_auto.py --force      # 强制重出
.venv/Scripts/python.exe scripts/report_auto.py --pdf        # 同时导 PDF（需服务在跑、未开密码）
```

Windows 双击 `scripts\report_auto.bat` 也行（等价于检查一次）。

- **判定依据**：对报告结果（去掉报告编号 / 生成时间）取 sha256。新增 / 删除 / 修改保单、
  跨过到期日、退保、补录责任、改测算参数、家庭成员变动——只要报告内容变了就会重出，
  不只是「保单数变了」；
- **默认输出**：`D://wordbuddy 国内\保险整理工具\托管报告\<家庭名>-保障检视报告-<YYYYMMDD>.docx`
  （当天重复生成覆盖同名文件；可用 `--out` 改目录）；
- **状态文件**：`data/insurance.db.report_auto_state.json` 记录上次指纹（按库名走，同目录放多个库互不干扰）；删掉它 = 下次必重出；
- **不依赖服务**：直接读 SQLite 出 Word；只有 `--pdf` 才需要服务在跑（浏览器打印页面）。
  服务开了访问密码时 `--pdf` 会提示跳过，不影响 Word。

设成「每天自动跑」：Windows 任务计划程序新建基本任务 → 每 1 天 → 启动程序填
`scripts\report_auto.bat`。因为没变化会自动跳过，跑得再勤也不会生成重复文件。

---

## 六、保单收件箱与自动出报告（v1.11）

**一句话**：把保单 PDF 丢进 NAS 文件夹 → 网页「保单收件箱」里出来一份预填好的表单 →
对着原图核对一下点「保存并建档」，PDF 自动挂成该保单的附件。**原文件不动**。

### 怎么用（三步）

**1. 把 PDF 放进保单文件夹**

- 极空间：`/SATA存储1/我的文件/我的保单`（`docker-compose.yml` 里已经按这个路径挂好了，只读）
- 本地运行：项目目录下的 `./inbox`（或用环境变量 `INBOX_DIR` 指到别处）
- 支持 PDF（电子保单、扫描件都行），**子文件夹里的也会扫到**；
  不支持直接丢图片 / 加密 PDF（会显示 `failed` 并写明原因）

**2. 等一会儿，或点「立即扫描」**

- 容器内默认每 **60 秒**扫一次（`INBOX_SCAN_SECONDS` 可调）；收件箱页右上角「立即扫描」立刻扫
- 只读取文件：不移动、不重命名、不删除、不改内容
- **按内容 sha256 去重**：同一份文件放两次、改名、挪到子目录都只入队一次；
  已建档 / 已忽略的不会再出现（就算把它挪个位置）
- 解析不出来的也会入队（状态 `failed`，页面标「无法解析」），**不会悄悄丢掉**，让你决定怎么填

**3. 核对 → 保存建档**

- 左边是 PDF 原页预览（后端渲染成图片，**不依赖浏览器的 PDF 插件**，手机也能看；可翻页、可「打开原 PDF」）
- 右边是预填表单：保险公司 / 产品名称 / 险种 / 保单号 / 生效日 / 保额 / 每期保费 /
  缴费方式 / 缴费年限 / 保障期限 / 投保人 / 被保人
- 投保人 / 被保人跟家庭成员**同名会自动选中**对应成员；没匹配上就手动选
- 点「保存并建档」→ 建保单 + 这份 PDF 挂为附件 → 自动选下一条
- 不是保单的（比如缴费凭证、重复件）点「忽略」；之后在「全部」里找到它，点「恢复为待确认」还能接着录

### 它是怎么识别的

两步走：

1. **先读文字层**：`pypdfium2` 取 PDF 前 3 页文字，去空白后 ≥20 字就认为「有文字层」，
   直接用正则 + 险种关键词库抽取（电子保单基本都走这条）。
2. **没有文字层（扫描件 / 图片）→ OCR**：把前 2 页按 2 倍分辨率渲染成图，
   `RapidOCR` 识别文字后再走同一套解析。

所以要清楚两件事：

- **只填能确定的字段**，没识别到就留空，绝不编一个数字出来；
- **识别错了很正常**（表格线、手写批注、歪斜、阴影都会影响扫描件），
  所以才有「核对」这一步——表单是给你改的，不是替你签字。

### 识别质量（v1.11.2 修了什么）

v1.11.0 在真实保单上跑出来的字段有不少错，v1.11.2 集中修了：

| 问题（v1.11.0） | 修法（v1.11.2） |
|---|---|
| 只读前 3 页 → 「保险单」页在第 4–6 页的保单什么都抽不到 | 文字层读**前 20 页**（几乎不耗时）；扫描件 OCR 最多试 4 页、读到够用就停 |
| 公司名抓到整句：「衷心地感谢您对众安在线财产保险股份有限公司」 | 截掉「对 / 向 / 由 / 感谢」之前的引导语，只留机构名 |
| 医疗险被判成财产险（公司名里有「财产保险」） | 判险种前先删掉所有公司名；正文兜底改成**按命中次数打分** |
| 姓名抓到「信息」「申请」「批单号码」「清单」 | 按投保人 / 被保人角色收集候选，过滤栏目名；支持表头换行、同段「姓名 张三 性别」等版式 |
| 保费取到「不含税保费 83.25」而不是「合计 86.00」 | 优先「保险费合计 / 保费合计」；容忍「（大写）…（小写）RMB 286.00」这种中间文字 |
| 意外险保额取到子责任限额（1 万），或把「10 万」当 10 元 | 意外险先认「意外身故 … 金额」，且金额至少 4 位数、支持「万」；医疗险取「最高保险金额」表的最大值 |
| 只有「生效日期：」才认日期 | 也认「保险期限 … 2026年05月17日 … 起」这种起保写法 |
| 没识别出字段时页面一片空白，不知道是没识别还是识别为空 | 顶部出现提示条：「没识别出可用字段，请对着原文手动填写」 |

v1.11.2 又在极空间 16 份真实保单的二次扫描结果上补了几处：产品名不被「保额 / 金额」误滤、
条款目录里的「基本保险金额 8.5」不再当保额（保额 < 1000 元一律不认）、公司名截掉「均指」等引导语、
产品名去掉项目符号与「币值单位」后缀、加密 PDF（空口令）打开时再试一次空口令。

### 自动出报告（容器内，v1.11 起）

v1.10 的 `scripts/report_auto.py` 是给本地用的；现在**容器里自带一份**：

- 后台每 5 分钟（`REPORT_AUTO_SECONDS`）算一次报告指纹，**内容变了才重出**，没变什么都不做；
- 输出到数据目录下的 `reports/`：容器内 `/app/data/reports/<家庭名>-保障检视报告-<YYYYMMDD>.docx`。
  因为 `/app/data` 挂的就是你 NAS 上的数据文件夹，所以**在 NAS 上直接能看到 `reports/`**；
- 报告页顶部会显示一行「已开启自动出报告 · 最近生成 xxx.docx（时间）」；
- 和页面的九章报告用同一个 `build_report()`，不会出现「页面变了、文档没变」。

> 本地运行 / 不想开后台，继续用 `scripts/report_auto.py` 即可（见上一节），两者指纹口径一致，互不冲突。

### 新增环境变量（v1.11）

| 变量 | 默认 | 说明 |
|---|---|---|
| `INBOX_DIR` | 容器 `/app/inbox`；本地 `./inbox` | 保单文件夹在容器内的路径 |
| `INBOX_SCHEDULER` | `true` | 后台是否定时扫描（`false` 仍可点「立即扫描」） |
| `INBOX_SCAN_SECONDS` | `60` | 后台扫描间隔（秒） |
| `REPORT_AUTO` | `true` | 是否自动出报告 Word |
| `REPORT_DIR` | 容器 `/app/data/reports`；本地 `./data/reports` | 自动报告输出目录 |
| `REPORT_AUTO_SECONDS` | `300` | 自动检查间隔（秒） |

### 从 v1.10 升级到 v1.11

1. 下载 `family-insurance-manager-1.11.2-amd64.tar` → 极空间「镜像 → 本地镜像 → 导入」；
2. 改 `docker-compose.yml`（仓库里的已是 v1.11 版本，三处对照着改）：
   - `image:` → `family-insurance-manager:1.11.2`
   - `volumes:` 保留数据目录那一行，再加保单文件夹：`/SATA存储1/我的文件/我的保单:/app/inbox:ro`
   - `environment:` 加 `INBOX_DIR: /app/inbox` 和 `REPORT_DIR: /app/data/reports`
3. 重新创建项目（Compose → 停止 → 编辑 → 创建）。**数据库不用迁移**，原有数据原样保留，
   新表 `inbox_items` 启动时自动建。
4. 确认新容器正常后，把旧镜像删掉省磁盘（极空间：Docker → 镜像 → 选中旧 tag → 删除）。

> 镜像 tar 是 **507 MB**（v1.10 是 163 MB）：多的是 OCR 那一套——
> `opencv-python-headless`（cv2 76 MB + 依赖库 90 MB）、`onnxruntime` 73 MB、`numpy` 53 MB、
> `rapidocr` 中文模型 14 MB、`pypdfium2` 9 MB 等。这是跑扫描件的硬成本。
> （v1.11.0 曾用带 GUI 的 `opencv-python`，tar 有 618 MB；v1.11.2 换成 headless 版，**小了 111 MB**，
> 功能不变——headless 只是去掉了 Qt/xcb 那套用不上的图形库。）
> 层的存储格式是**未压缩 tar**（与 v1.2 以来一致），所以数字看着大。

### 已知限制（v1.11）

- 只收 **PDF**，不收图片；手机拍的纸质保单请先转成 PDF 再放进去；
- 带打开密码的加密 PDF 读不了；
- 只读前几页（文字层 3 页 / OCR 2 页），条款首页是目录的会抽不到字段，直接手填；
- 识别是「给建议值」，**不保证填对**，每一条都要人过一眼再保存。

---

## 七、Docker 部署

### 极空间 NAS 部署

如果你要部署到**极空间 NAS**（或其他支持 Docker 的 NAS），请看专门的新手图文指南：**[docs/DEPLOY-ZSPACE.md](docs/DEPLOY-ZSPACE.md)**。

**镜像已经打包好并发布到本仓库的 Release**（无需安装 Docker）：

- 下载：**[v1.11.2 Release](https://github.com/Zuomeng00/family-insurance-manager/releases/tag/v1.11.2)**
  → 附件 `family-insurance-manager-1.11.2-amd64.tar`（506.7 MB，linux/amd64）
- 本地构建产物：`dist/family-insurance-manager-1.11.2-amd64.tar`（531,312,640 字节）
- sha256: `97e9e66c713f40778cd74d688cf558718f38d5866f814fc34c59c9d407f062b9`
- 镜像: `family-insurance-manager:1.11.2`（ID `sha256:784e90eaf98b…`）

> 想回滚到 v1.10.0：[v1.10.0 Release](https://github.com/Zuomeng00/family-insurance-manager/releases/tag/v1.10.0)（`70af59de…`，171,028,480 字节，163.1 MB）。
> 更早的：[v1.9.0](https://github.com/Zuomeng00/family-insurance-manager/releases/tag/v1.9.0)（`d4623abf…`，157,614,080 字节）。

> ⚠️ v1.11 的 tar 约 **507 MB**（v1.10 是 163 MB）：多的是 OCR 那套依赖——
> `opencv-python-headless` 解压后约 166 MB、`onnxruntime` 约 73 MB、`numpy` 约 53 MB、
> `rapidocr` 的中文识别模型约 14 MB、`pypdfium2` / Pillow 等约 25 MB。
> 层的存储格式是**未压缩 tar**（和 v1.2 以来一样），所以体积就是这么大，不是打坏了。

> 仓库本身不存放大文件（GitHub 单文件上限 100 MB），**镜像统一发布到 Releases**。
> 每个版本的 tar 作为对应 tag 的附件上传，下载后核对 sha256 再导入。

把它上传到极空间 → `Docker → 镜像 → 本地镜像 → 导入镜像 → 从极空间导入` → 再 `Docker → Compose → 新增项目`（粘贴 `docker-compose.yml`，**记得把 volumes 里的 `/REPLACE_ME/data` 换成用「查询路径」拿到的真实路径**；v1.11 多了一行保单文件夹 `/SATA存储1/我的文件/我的保单:/app/inbox:ro`，路径不同也要改）即可。

> 该 tar 是在**没有任何容器工具**的电脑上，按 `docker save` 经典格式用纯 Python 脚本组装出来的
> （见 `tools/offline-image-build/`）。已通过 **106 项**静态校验（含 history 与层数关系、
> 每层 `VERSION`+`json`+`layer.tar` 三件套）。v1.2 的镜像**已在极空间上实跑成功**，v1.3~v1.11 沿用同源结构。
> 报错排查见 `docs/DEPLOY-ZSPACE.md` 5.1 节。

### 自己构建（需要 Docker）

```bash
# Windows: scripts\build-image.bat    macOS/Linux:
chmod +x scripts/build-image.sh   # 首次运行前赋予可执行权限（仅需一次；macOS/Linux）
./scripts/build-image.sh
```

它会自动「构建镜像 → 导出 `dist/family-insurance-manager-1.2.0.tar`」，然后把该 tar 上传到极空间导入即可（详见指南）。

### 一条命令启动（本机 / 已装 Docker 的机器）

```bash
docker compose -f docker-compose.build.yml up -d --build
```

启动后访问 <http://localhost:8000>。

> 说明：`docker-compose.yml` 是**极空间运行用**（只有 `image:`，无 `build:`）；
> `docker-compose.build.yml` 是**本机构建/试跑用**（含 `build:`）。二者分工不同，勿混用。

### 数据持久化

`docker-compose.yml` 将宿主机 `./data` 目录挂载到容器 `/app/data`，其中保存 SQLite 数据文件
（`./data/insurance.db`）与电子保单 PDF（`./data/attachments/`），**重启 / 重建容器数据不丢**。
两者同在 `./data` 下，因此**只需一个卷**即可同时持久化数据库与附件。

### 常用命令

```bash
docker compose logs -f          # 查看日志
docker compose ps               # 查看容器与健康状态（healthy）
docker compose down             # 停止并移除容器（数据仍保留在 ./data）
```

> 镜像内置 `HEALTHCHECK`，使用 Python 标准库探测 `GET /api/health`（镜像内不含 curl）。

---

## 八、API 概览

所有接口位于 `/api` 前缀下，成功直接返回资源对象，错误统一返回
`{ "code": "...", "message": "...", "detail": ... }`。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查（含数据库连通性） |
| GET | `/api/meta/enums` | 前端下拉框枚举字典（一次取全 7 组） |
| GET/POST | `/api/members` | 成员列表 / 新增 |
| PUT/DELETE | `/api/members/{id}` | 成员编辑 / 删除（被保单引用返回 409） |
| GET/POST | `/api/policies` | 保单列表（支持筛选 / 搜索）/ 新增 |
| GET/PUT/DELETE | `/api/policies/{id}` | 保单详情 / 编辑 / 删除（删除返回 `deletedAttachments`） |
| POST | `/api/policies/{id}/pay-next` | 登记下一期缴费（把最早未缴期次标记为已缴） |
| POST | `/api/policies/batch-update` | 批量编辑售后字段（只覆盖显式填写的字段） |
| GET | `/api/policies/suggestions` | 售后字段「常用值」聚合（可选 `limit`，默认 20） |
| POST/GET | `/api/policies/{id}/attachments` | 附件上传（multipart `files`）/ 列表 |
| DELETE | `/api/policies/{id}/attachments/{attId}` | 删除单个附件 |
| GET | `/api/policies/{id}/attachments/{attId}/content` | 附件查看 / 下载（`?disposition=inline\|attachment`，默认 `inline`） |
| GET/PUT | `/api/policies/{id}/coverages` | 读取责任明细（含该险种模板）/ **全量替换** |
| GET | `/api/inbox/items` | 收件箱列表（可选 `status=pending\|failed\|ignored\|imported`，v1.11） |
| POST | `/api/inbox/scan` | 立即扫描保单文件夹（幂等，按内容去重） |
| GET | `/api/inbox/items/{id}/meta` | 该条 PDF 的页数等元信息 |
| GET | `/api/inbox/items/{id}/pages/{n}` | 第 n 页渲染成 PNG（0 基，预览用） |
| GET | `/api/inbox/items/{id}/file` | 原 PDF 文件（「打开原 PDF」） |
| POST | `/api/inbox/items/{id}/import` | 确认建档：建保单 + 把这份 PDF 挂为附件 |
| POST | `/api/inbox/items/{id}/ignore` / `/restore` | 忽略 / 恢复（只改状态，不动原文件） |
| DELETE | `/api/inbox/items/{id}` | 从收件箱列表移除记录（**不删**用户文件夹里的 PDF） |
| GET | `/api/report` | 生成托管报告（**每次现算**，不缓存） |
| GET | `/api/report/auto` | 自动出报告状态（是否开启 / 输出目录 / 最近生成的文件，v1.11） |
| PUT | `/api/report/params` | 保存测算参数（未传的键不改，传 `null` 清空） |
| GET | `/api/report/export.docx` | 导出 Word（与页面同一份现算结果） |
| GET | `/api/stats/dashboard` | 看板聚合数据（可选 `today=YYYY-MM-DD`） |
| GET/PUT | `/api/stats/exclusions` | 读取 / 全量替换「不计入统计」排除配置 |
| GET/PUT | `/api/notifications/settings` | 读取 / 部分更新通知配置（Webhook 回显已脱敏） |
| POST | `/api/notifications/test` | 立即发送一条测试消息（不受开关 / 时间限制） |
| GET | `/api/auth/status` | 访问密码状态（公开：是否启用 / 是否已登录） |
| POST | `/api/auth/login` | 用访问密码登录（写入 HttpOnly Cookie；错 5 次限速） |
| POST | `/api/auth/logout` | 退出登录（清除 Cookie，幂等） |
| PUT | `/api/auth/password` | 设置 / 修改访问密码（已启用时须带 `currentPassword`） |
| PUT | `/api/auth/enabled` | 开启 / 关闭访问密码（开启前必须已设密码） |

> 除 `/api/health`、`/api/meta/enums` 与 `/api/auth/*` 外，其余接口在开启访问密码后都需要登录态，否则返回 `401 UNAUTHORIZED`。

交互式接口文档：启动后访问 `/docs`（Swagger UI）。

---

## 九、项目结构

```
保险整理工具/
├── app/                # FastAPI 后端（routers / services / models / calc 分层）
├── static/             # 无构建前端（index.html + css + js）
│   ├── js/views/       # dashboard / policies / members / report / settings / login（登录闸门）
│   ├── js/components/  # modal / policyForm / memberForm / coverageModal / batchEditModal …
│   └── js/             # main(路由) / api / store / format / chart
├── tests/              # 后端测试（pytest）
├── data/               # 运行期数据目录（数据库 + 附件，运行时生成）
│   ├── insurance.db    # SQLite 数据库
│   └── attachments/    # 电子保单 PDF
├── docs/               # PRD、架构文档与部署指南
│   └── DEVELOPMENT-HISTORY.md   # 开发全过程记录（v1.0→v1.11，为什么这么改都在这）
├── scripts/            # 一键构建镜像并导出 tar；report_auto.py 自动出托管报告
├── tools/offline-image-build/  # 无 Docker 组装镜像的脚本（step1~step5）
├── dist/               # 镜像 tar 产物
│   └── family-insurance-manager-1.11.2-amd64.tar  # 已预构建好，可直接导入
├── requirements.txt    # 运行依赖（== 锁定）
├── requirements-ocr.txt  # OCR 引擎 rapidocr（--no-deps 单独装，避免拖入带 GUI 的 opencv）
├── Dockerfile          # 单阶段镜像
├── docker-compose.yml        # 极空间运行用（只有 image:）
├── docker-compose.build.yml  # 本机构建 / 试跑用（含 build:）
└── README.md
```

---

## 十、开发与测试

```bash
# 安装开发依赖
pip install -r requirements-dev.txt

# 运行后端测试
pytest -q
```

前端为原生静态资源，修改 `static/` 下的文件后刷新浏览器即可，无需任何构建步骤。

---

## 十一、常见问题

- **端口被占用**：设置 `PORT` 环境变量改用其他端口，或修改 `docker-compose.yml` 的端口映射。
- **想重置数据**：停止服务后删除 `data/insurance.db`（数据库）与 `data/attachments/`（PDF 附件），下次启动会重新建表。
- **数据在哪**：都在 `./data/` 下——数据库 `./data/insurance.db`、PDF 附件 `./data/attachments/`（本地或 Docker 宿主机同路径）。
- **收不到企业微信提醒**：先点「立即发送测试」——
  - 提示 `Webhook 地址无效或机器人已被移除` → 回群里重新复制地址；
  - 提示发送成功但群里没消息 → 检查机器人是否被移出群 / 群是否被折叠免打扰；
  - **微信里只看到「暂不支持此消息类型，点击前往企业微信查看」** → 那是 v1.8.0 的老问题（当时发的是 markdown），升级到 **v1.8.1 及以上**（当前 v1.11.2）即好——现在发的是纯文本，微信里直接可读；
  - 测试能发、但到点没发 → 确认「启用每日提醒」已开、且**当天确实有**临近到期或待缴的保单（没有就不发空消息）；容器时区不对也会导致「到点」判断偏移，`docker-compose.yml` 已固定 `TZ=Asia/Shanghai`。
- **改了提醒天数没生效**：保存后由后台任务在**下一个整分钟**重新判断，不会立刻补发当天消息（当天已发过就不再发）。
- **忘了访问密码**：见 [四、访问密码 → 忘了密码怎么办](#忘了密码怎么办)。最快的是在 `docker-compose.yml` 里加 `AUTH_DISABLED=true` 重启，进去重设后再删掉。
- **密码对却一直要求重新登录**：多半是用 `https` 之外的域名 / IP 混着访问——Cookie 是按域名存的，换个地址访问等于换个新会话。固定用同一个地址打开即可。
- **开启访问密码后企业微信提醒还发吗**：发。提醒是服务端自己发出去的，和浏览器是否登录无关。
- **收件箱里没有出现我丢进去的 PDF**（v1.11）：
  - 先点收件箱页右上角「**立即扫描**」；
  - 文件必须是 `.pdf`（大小写都行），放在挂载的那个文件夹里（极空间是 `/SATA存储1/我的文件/我的保单`，含子文件夹）；图片不行；
  - **同一份文件只入队一次**（按内容 sha256）：之前已建档 / 已忽略的不会再出现；忽略的到「全部」里点「恢复为待确认」；
  - 页面顶部如果有一条黄色提示「找不到收件箱目录 /app/inbox」→ compose 里 volumes 右边 / `INBOX_DIR` 没对上，或文件夹路径写错；
  - 目录能读到但列表一直空 → 看服务日志（`docker logs family-insurance-manager`）有没有 `收件箱后台扫描失败`。
- **收件箱识别出来的字段是错的 / 空白的**：识别只是预填，直接改表单就行；扫描件识别率有限，字段少是正常的。想确认它读到了什么，点表单下方「识别原文」展开看原文。
- **自动报告没生成**：报告内容没变化时本来就不重出（这是设计）；去报告页顶部看「最近生成」的时间和文件名。确认 `REPORT_AUTO` 没被关掉、容器内 `/app/data/reports` 可写（它就在你挂的 `data/` 文件夹下）。
- **NAS 上 `data/` 里多了个 `reports/` 文件夹**：那是 v1.11 的自动报告输出，可以留着也可以删（下一份报告还会写回来）。
