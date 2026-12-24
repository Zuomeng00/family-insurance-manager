# 家庭保险整理工具 — v1.11 增量架构设计：保单收件箱（OCR）+ 容器内自动出报告

> **版本号**：`app/__init__.py` → **1.11.2**（v1.11.0 → 1.11.2：解析器按真实保单修正 + 镜像换 headless opencv）
> `docker-compose.yml` / `docker-compose.build.yml`、`Dockerfile` LABEL、
> `tools/offline-image-build/step3~5` 同步。
>
> **一句话**：把保单 PDF 丢进 NAS 的文件夹 → 自动发现、自动识别（文字层 / OCR）→
> 网页里带着预填表单出现 → 对一眼、点保存 = 建档 + 挂附件；同时容器内每天/有变化时
> 自动生成托管报告的 Word。

---

## 1. 需求

用户原话（NAS 部署后）：

> 「我把保单上传到对应文件夹，就能自动识别保单信息，自动整理录入管理工具，可以做到吗」
> 「两步都做可以实现吗？你直接做吧。保单文件夹在 `/SATA存储1/我的文件/我的保单`」

先给了实话：**全自动准确入库做不到**。原因是用户库里那份 PDF 是纯图片扫描件
（1 页、0 字体、2 张图、文字层 0 字节）——必须 OCR，而 OCR 对保额 / 日期 / 姓名这类
关键字段错一位就会入错账。所以方案定为「**自动识别出候选值 + 人工确认**」，
并另外把「自动出报告」也做进容器。

## 2. 三条边界（设计红线）

1. **不动用户的文件**：收件箱目录以 `:ro` 只读挂载；不移动、不重命名、不删除。
   建档时把 PDF **复制**进应用自己的 `attachments/`。
2. **识别只是候选**：`extracted_json` 永远只是给表单预填的建议值；没识别出东西也照样入队，
   用户可手动填。绝不静默创建保单。
3. **同一份文件只入队一次**：按内容 sha256 去重（改名、复制一份再丢都认得出）。

## 3. 数据模型：`InboxItem`（新表，`create_all` 自动建，零迁移）

| 列 | 说明 |
|---|---|
| `id` | `inb_` + 12 hex |
| `file_name` / `rel_path` | 原文件名 / 相对收件箱目录的路径（保留子目录） |
| `file_hash` | sha256，唯一索引（去重依据） |
| `file_size` | 字节 |
| `status` | `pending` 待确认 / `imported` 已建档 / `ignored` 已忽略 / `failed` 无法解析 |
| `source_kind` | `text` 文字层 / `ocr` 图片识别 / `none` 未识别出文字 |
| `extracted_json` | 识别出的候选字段（camelCase，直接喂表单） |
| `raw_text` | 识别原文（截断 8000 字，给用户核对用） |
| `policy_id` | 建档成功后指向的保单 |
| `error` | 无法解析的原因 |

## 4. 识别管线

```
扫描目录（rglob *.pdf，跳过 . 与 ~$ 开头）
  └─ sha256 去重
       └─ extract_text()
            ├─ pypdfium2 读文字层（前 3 页）；去空白 ≥ 20 字 → kind=text
            └─ 文字层为空 → 渲染前 2 页（scale 2.0）→ RapidOCR → kind=ocr
       └─ policy_parser.parse_policy(text) → 候选字段
```

**为什么用 RapidOCR（`rapidocr-onnxruntime`）**：纯 pip wheel（CPython 3.13 / manylinux 都有），
不需要装系统包、不需要联网推理、模型随包 ~12MB；中文识别质量对清晰的扫描件够用
（实测识别一行「保险金额：人民币 300,000.00 元」完全正确）。

**预览不走浏览器 PDF 插件**：后端用 pypdfium2 把每页渲染成 PNG（`/pages/{n}`），
前端用 `<img>` 显示、支持翻页。原因：无头环境 / 手机浏览器里 iframe 嵌 PDF 经常空白，
而「对照原文核对」是这个页面的核心动作。

## 5. 字段抽取规则（`policy_parser.py`）

先 `normalize`：全角→半角、去掉汉字之间被 OCR 插的空格（**保留换行**——行结构是识别
「标签: 值」的关键）、数字之间空格合并、冒号两侧不留空格、数字与单位之间的空格去掉。

再按标签匹配：

| 字段 | 规则（节选） |
|---|---|
| 保险公司 | `XX人寿/财产/健康/…保险股份有限公司` |
| 产品名称 | `险种名称 / 保险名称 / 产品名称 / 主险名称 / 险种` 后的值，遇到下一个标签截断 |
| 险种 | 产品名关键词：意外 → 重疾 → 医疗 → 寿险 → 年金 → 分红 → 教育金 → 车险 → 财产险 |
| 保单号 | `保险单号 / 保单号 / 保险合同编号 / 合同编号` + 6–30 位字母数字；写进备注 |
| 生效日 | `合同生效日 / 生效日期 / 保险期间自` + 合法日期校验 |
| 保额 / 保费 | `保险金额 / 保额`、`保险费 / 保费`（**排除「保险费率」**）+ 金额合理性 |
| 缴费方式 | 趸交优先；否则 月交/月缴 或 年交/年缴 |
| 保障期限 | `终身 / N年 / 至N岁` → 终身 / 固定年限 / 至某年龄 |
| 缴费期限 | `趸交 / N年 / 至N岁` → 趸交 / 固定年限 / 交至某年龄 |
| 姓名 | 投保人 / 被保险人（2–4 个汉字，带停用词前瞻）→ 用于匹配家庭成员 |

**已知局限**（诚实写进文档，不藏着）：扫描件质量差、手写体、竖排、表格里的数字串行时可能认错；
所以永远需要人工确认。各公司版式差异也意味着不能保证全部抽到。

## 6. 接口（全部在 `_PROTECTED` 下）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/inbox/items` | 列表（待确认排最前）+ `pendingCount` + 目录是否存在 |
| POST | `/api/inbox/scan` | 立即扫描（同步，幂等） |
| GET | `/api/inbox/items/{id}/file` | 原 PDF（inline） |
| GET | `/api/inbox/items/{id}/pages/{n}` | 第 n 页渲染成 PNG（预览用） |
| GET | `/api/inbox/items/{id}/meta` | 页数 |
| POST | `/api/inbox/items/{id}/import` | 建档：创建保单 + 复制 PDF 成附件 + 标记 imported |
| POST | `/api/inbox/items/{id}/ignore` / `restore` | 忽略 / 恢复 |
| DELETE | `/api/inbox/items/{id}` | 移除记录（不删原文件） |
| GET | `/api/report/auto` | 自动报告状态（是否开启、目录、最近文件） |

`import` 的顺序：**校验文件（存在、大小、可读）→ 创建保单 → 挂附件 → 标记**。
若附件挂载失败，返回错误里带上已创建的保单 id，不会出现「记录标了已建档、其实没保单」。

## 7. 容器内定时任务（`main.py` lifespan）

| 任务 | 间隔 | 行为 |
|---|---|---|
| `inbox-scan` | `INBOX_SCAN_SECONDS`（默认 60s） | 扫描入队 + 识别 |
| `report-auto` | `REPORT_AUTO_SECONDS`（默认 300s） | 报告内容指纹有变化 → 写 Word 到 `REPORT_DIR`（默认 `/app/data/reports`） |

两者都「无变化跳过」；单个任务异常只记日志，不影响服务与其它任务。
开关：`INBOX_SCHEDULER` / `REPORT_AUTO`（环境变量，默认 `true`）。

自动报告指纹 = `build_report()` 结果去掉 `meta.reportNo` / `meta.generatedAt` 后取 sha256，
与 `scripts/report_auto.py` 同一口径。

## 8. 部署变化

- **新增只读挂载**：`/SATA存储1/我的文件/我的保单:/app/inbox:ro`（已写进 `docker-compose.yml`）
- 环境变量：`INBOX_DIR=/app/inbox`、`REPORT_DIR=/app/data/reports`（默认值已是这个）
- 数据卷里会多一个 `reports/` 子目录（自动生成的 Word）
- **镜像体积**：新增 `rapidocr-onnxruntime` + `onnxruntime` + `opencv-python-headless` + `numpy` 等，
  依赖层解压后 397 MB（headless opencv 约 166 MB；v1.11.0 用的 `opencv-python` 带 Qt 是 277 MB），
  镜像 tar **506.7 MB**（531,312,640 字节，sha256 `97e9e66c…`）。这是 OCR 的代价，换来完全离线可用。
- **依赖安装**：`rapidocr-onnxruntime` 单列 `requirements-ocr.txt`，用 `--no-deps` 安装
  （它声明的 `opencv-python` 会把带 GUI 的大包拖进来）。

## 9. 前端

- 顶栏新 tab「保单收件箱」→ `static/js/views/inbox.js`
- 左：条目列表（待确认 / 全部 两个筛选）；右：PDF 页面图片预览 + 翻页 +
  「打开原 PDF」+ 复用 `createPolicyForm` 的预填表单 + 可展开的「识别原文」
- 保存按钮 → `POST /import` → 提示 → 自动选中下一条待确认
- 报告页顶部多一行「已开启自动出报告：…（最近：xxx.docx）」

## 10. 测试

- `tests/test_policy_parser.py` 8 例：全字段、OCR 逐字断开、至某年龄、月缴、费率误判、坏日期
- `tests/test_inbox_api.py` 16 例：扫描 / 幂等 / 按内容去重 / 子目录 / 非 PDF / 超大失败 /
  预览 PNG / 建档挂附件 / 重复建档 409 / 源文件消失 404 / 忽略恢复删除 / 鉴权
- `tests/test_report_auto_service.py` 4 例
- 全量：**530 passed**（v1.10 基线 496 + 34）
