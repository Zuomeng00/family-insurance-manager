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

## 六、Docker 部署

### 极空间 NAS 部署

如果你要部署到**极空间 NAS**（或其他支持 Docker 的 NAS），请看专门的新手图文指南：**[docs/DEPLOY-ZSPACE.md](docs/DEPLOY-ZSPACE.md)**。

**镜像已经打包好并发布到本仓库的 Release**（无需安装 Docker）：

- 下载：**[v1.10.0 Release](https://github.com/Zuomeng00/family-insurance-manager/releases/tag/v1.10.0)**
  → 附件 `family-insurance-manager-1.10.0-amd64.tar`（163.1 MB，linux/amd64）
- 本地构建产物：`dist/family-insurance-manager-1.10.0-amd64.tar`（171,028,480 字节）
- sha256: `70af59de85a5967acd2512c2a0216f958f2bb19a85c579b037ec42b2fc18c9ef`
- 镜像: `family-insurance-manager:1.10.0`

> 想回滚到 v1.9.0：[v1.9.0 Release](https://github.com/Zuomeng00/family-insurance-manager/releases/tag/v1.9.0)（`d4623abf…`，157,614,080 字节）。

> 仓库本身不存放大文件（GitHub 单文件上限 100 MB），**镜像统一发布到 Releases**。
> 每个版本的 tar 作为对应 tag 的附件上传，下载后核对 sha256 再导入。

把它上传到极空间 → `Docker → 镜像 → 本地镜像 → 导入镜像 → 从极空间导入` → 再 `Docker → Compose → 新增项目`（粘贴 `docker-compose.yml`，**记得把 volumes 里的 `/REPLACE_ME/data` 换成用「查询路径」拿到的真实路径**）即可。

> 该 tar 是在**没有任何容器工具**的电脑上，按 `docker save` 经典格式用纯 Python 脚本组装出来的
> （见 `tools/offline-image-build/`）。已通过 **106 项**静态校验（含 history 与层数关系、
> 每层 `VERSION`+`json`+`layer.tar` 三件套）。v1.2 的镜像**已在极空间上实跑成功**，v1.3 沿用同源结构。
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

## 七、API 概览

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
| GET | `/api/report` | 生成托管报告（**每次现算**，不缓存） |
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

## 八、项目结构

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
│   └── DEVELOPMENT-HISTORY.md   # 开发全过程记录（v1.0→v1.10，为什么这么改都在这）
├── scripts/            # 一键构建镜像并导出 tar；report_auto.py 自动出托管报告
├── tools/offline-image-build/  # 无 Docker 组装镜像的脚本（step1~step5）
├── dist/               # 镜像 tar 产物
│   └── family-insurance-manager-1.10.0-amd64.tar  # 已预构建好，可直接导入
├── requirements.txt    # 运行依赖（== 锁定）
├── Dockerfile          # 单阶段镜像
├── docker-compose.yml        # 极空间运行用（只有 image:）
├── docker-compose.build.yml  # 本机构建 / 试跑用（含 build:）
└── README.md
```

---

## 九、开发与测试

```bash
# 安装开发依赖
pip install -r requirements-dev.txt

# 运行后端测试
pytest -q
```

前端为原生静态资源，修改 `static/` 下的文件后刷新浏览器即可，无需任何构建步骤。

---

## 十、常见问题

- **端口被占用**：设置 `PORT` 环境变量改用其他端口，或修改 `docker-compose.yml` 的端口映射。
- **想重置数据**：停止服务后删除 `data/insurance.db`（数据库）与 `data/attachments/`（PDF 附件），下次启动会重新建表。
- **数据在哪**：都在 `./data/` 下——数据库 `./data/insurance.db`、PDF 附件 `./data/attachments/`（本地或 Docker 宿主机同路径）。
- **收不到企业微信提醒**：先点「立即发送测试」——
  - 提示 `Webhook 地址无效或机器人已被移除` → 回群里重新复制地址；
  - 提示发送成功但群里没消息 → 检查机器人是否被移出群 / 群是否被折叠免打扰；
  - **微信里只看到「暂不支持此消息类型，点击前往企业微信查看」** → 那是 v1.8.0 的老问题（当时发的是 markdown），升级到 **v1.8.1 及以上**（当前 v1.10.0）即好——现在发的是纯文本，微信里直接可读；
  - 测试能发、但到点没发 → 确认「启用每日提醒」已开、且**当天确实有**临近到期或待缴的保单（没有就不发空消息）；容器时区不对也会导致「到点」判断偏移，`docker-compose.yml` 已固定 `TZ=Asia/Shanghai`。
- **改了提醒天数没生效**：保存后由后台任务在**下一个整分钟**重新判断，不会立刻补发当天消息（当天已发过就不再发）。
- **忘了访问密码**：见 [四、访问密码 → 忘了密码怎么办](#忘了密码怎么办)。最快的是在 `docker-compose.yml` 里加 `AUTH_DISABLED=true` 重启，进去重设后再删掉。
- **密码对却一直要求重新登录**：多半是用 `https` 之外的域名 / IP 混着访问——Cookie 是按域名存的，换个地址访问等于换个新会话。固定用同一个地址打开即可。
- **开启访问密码后企业微信提醒还发吗**：发。提醒是服务端自己发出去的，和浏览器是否登录无关。
