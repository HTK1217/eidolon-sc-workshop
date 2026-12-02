# eidolon-sc-workshop

Eidolon-SC 的玩法 fork。

- **本仓库**：https://github.com/HTK1217/eidolon-sc-workshop
- **上游**：[Sallyn0225/eidolon-sc](https://github.com/Sallyn0225/eidolon-sc)
- **基线**：上游 **v0.5.4**（`da5dca86`）；本 fork 在其后的 59 个本地提交上整理
- **许可证**：**AGPL-3.0-or-later**。非官方作品，角色由 AI 扮演，与版权方无关

相对上游，本 fork 加了四块和工作、记忆有关的内容：

1. **工作笔记本 + 公告板**：每位角色一本工作笔记本，另有一块同一制作人的所有角色共用的公告板；只在用户原样说出主题时进入提示词。
2. **记忆归属与 25% 传话**：记忆归记住它的那位角色所有，角色只检索自己那本；新记忆有 25% 的概率传给另一位角色，最多三位持有人。
3. **自定义工作模板 + 每人独立排期**：制作人自己写工作模板，按角色排进各自的一周；同一时间段对不同角色互不影响；开始前可改期或撤下。
4. **工作群**：2–10 位角色的群聊，回合制/自动对话、群记忆、群图标和背景、新对话与历史对话；群聊与一对一完全分开。

根目录的 `README.md` 保留上游原文；其中「跨角色共享记忆」等描述已被本 fork 改成「每条记忆有主人 + 25% 传话」，两者不一致时以本文件为准。

---

## 1. 工作笔记本 + 公告板

- **工作笔记本**：每位角色一本，条目是「主题 + 详细内容」，主题严格命中——聊天时用户的话里原样出现这个主题，她才会翻到那一条；不做向量检索、不做近义匹配。每位角色最多 200 条；主题相同的保存会覆盖，不新增。支持新建、编辑、删除，以及把条目复制到其他角色（目标角色已有同主题的条目会被覆盖）。
- **公告板**：所有角色共用一块，同样是「主题 + 内容」，最多 200 条，严格命中；和工作笔记本分开。
- 设置里两页都用和周日历同一款角色头像条选人（电脑折行、手机横滑）；公告板只有一个页面。
- 新表 `job_notes`、`bulletin_notes` 由模块启动时 `CREATE TABLE IF NOT EXISTS` 建，不需要手写迁移；删号时随 `USER_DATA` 一起删除。
- 没有新增 `.env`、外部服务或依赖；文案只有简体中文。

## 2. 记忆归属与 25% 传话

- 每条记忆有明确的**主人**（记住它的那位角色）。角色在回合里只检索自己那本；「回忆」仍只用于剧情。设置页顶部是角色选人条，选一位只看她那一本，每条标「亲口」或「听说自〇〇」。
- 新记忆写入时按 **25%** 的概率传给另一位角色：60% 选同组合、40% 选组合外，排除已持有人和传话的人。听说的人可以再传一手，每一跳各自独立 25%，一条记忆最多 **三位持有人**（A→B→C）。
- 听说的只是当时的快照，之后原话更新不会自动同步；B 只知道是听 A 说的，C 只知道是听 B 说的。「来源角色」只作内部追溯。
- 取代只发生在同一位主人自己的记忆之间；跨主人的 `supersedes` 忽略。清空一本不会删掉别人那本里的记忆；「全部清空」在页首。
- 群成员在自己的群里只想起自己**亲口听制作人说过**的一对一记忆（最多 3 条，按当前话题里的人名/关键词），不带听说来的，也不带别人的记忆本。
- **旧库迁移（破坏性，只影响本项目的 `memories` 表）**：`memory._open` 检测到旧 schema/旧唯一索引时会**重建 `memories` 表**（旧表 → `memories_before_ownership`），回填 `owner_character_id = source_character_id`、`learned_via='told'`、`relay_depth=0`、`heard_from_character_id=NULL`。唯一索引改为 `(user_id, owner_character_id, text)`。
  - **对应项目**：`eidolon-sc-workshop`（本 fork），SQLite 数据库默认 `backend/data/eidolon.db`。
  - **对应代码/表**：`backend/src/eidolon/memory.py` 的 `_open`，只重建 `memories` 表。
  - **不变**：旧行不删、id 不变、`memory_vectors` 不变。
  - **不受影响**：`conversations`、`messages`、`weekly_jobs`、`schedule_placements`、`group_*` 等。
  - **升级前必须备份数据库**；迁移后的库旧版本不一定能读，回滚要连备份一起回。
- 没有新增 `.env`、外部服务或依赖；随机只用标准库。

## 3. 自定义工作模板 + 每人独立排期

- **工作模板**：制作人自己写工作（名字、说明、类别、占几段、给哪些角色），按用户存，不写进 `characters/jobs.toml`；可以反复取用，同一周排多份。
- **她怎么知道**：她只被告知制作人给她排的、本周和下周已保存的工作；日程直接进提示词，**不需要用户原样说工作主题**。主题严格命中只用于工作笔记本和公告板。
- **进入周工作**：某一周第一次被读出时，把当时的模板抄进 `weekly_jobs`，每个绑定角色一份；之后模板改名/删除不影响已抄的那份。周工作行带 `user_id`、`template_id`，共享抽签行两者为 NULL。
- **反复取用**：模板栏点一下只在前端选中，真正点格子放下时才生成一份 `minted=1` 的周工作；再点同一模板取消选中，不会留下隐藏工作。
- **删模板**：只删还没排进任何日程的模板周工作；已排的块保留，下周不再生成。
- **按角色排期**：占用键从 `(day, slot)` 改为 `(character_id, day, slot)`；同一格不同角色可以各排一项，同一角色同格仍冲突。周视图用角色标签页切换；月视图每天按角色收成小圆点，点日期在下栏看明细。
- **改期/撤下**：只在放置的所有格子都还没开始时允许；`PATCH /api/schedule/weeks/{week}/{job_id}` 改期，`DELETE` 撤下（回到待排）；开始后 400 锁定。
- **旧库迁移**：`weekly_jobs` 的新列 `user_id`、`template_id`、`minted` 由 `schedule._open` 用 `PRAGMA table_info` + `ALTER TABLE` 就地补；旧行 `user_id/template_id` 为 NULL、`minted=0`，旧日程照常显示。`job_templates` 由模块自动建表/建索引。**不需要手写迁移脚本。**
- 日程/模板按原设计**不进数据包**；没有新增 `.env`、外部服务或依赖。

## 4. 工作群

- 导航「工作群」在「对话」之后；宽屏左栏群列表、右栏群聊页，窄屏一次一栏，群聊页首有返回键。
- 一个群 **2–10 位角色**（不含制作人）；建群时多选，群设置里可改名、增删成员、换群图标、设聊天背景色、解散。
- 已包含：回合制群聊、自动对话、群记忆、群图标/背景、新对话/历史对话；群聊和一对一完全分开，不写进 `conversations` / `messages`，不改一对一好感度。
- **回合制**：制作人说一句，按相关度选 1–2 位成员各回一句后停下；两人群默认两人都回，三人以上只选相关度 ≥ 0.35 的最多两位，若都不够则至少选最相关的一位。
- **自动对话**：页首开关；间隔 5–120 秒（默认 20），每话题句数上限 4–40（默认 12）。四层防无限循环：`max_lines` 硬上限；同一位成员不能连说两句以上；第 6 句起每 3 句问一次判断模型是否自然收尾；自动相关度阈值从 0.3 起每多一句加 0.035。关掉、开新对话、达到硬上限、判断模型收尾、没人接话都会停，并在页首下面写停止原因。
- **群记忆**：独立表 `group_memories`，每个群一套；记「关于制作人」和「成员自己说过的持久事实/计划/关系」。每条有主人；群内共享、提起时不转述来源；取代只在同一主人的记忆之间发生。
- **群成员的一对一记忆**：只从她自己亲口听过（`learned_via=told`、`source_character_id` 是她）的记忆里按话题取最多 3 条；不带别人、不带转述。这是第 2 节的归属模型，不是群记忆。
- **群记忆在群外**：她自己的群记忆可以在一对一和朋友圈回复里，只在当前这句话提到记忆里的人名/关键词时出现；只用她自己的。
- **对话分段**：`group_sessions` 保存每一段；`group_messages.session_id` 指向所属段；开新对话把旧段归档、关自动、重置话题，历史对话只读翻看。
- **旧库升级**：`groups._open` 用 `PRAGMA table_info` + `ALTER TABLE` 补 `group_chats.stop_reason`、`background_color`、`current_session_id` 和 `group_messages.session_id`；给旧群建一个当前 `group_sessions` 行，把旧消息归进去。`group_memory._open` 给 `group_memories` 补 `about`（旧行默认 `producer`）。六张群表全部由模块启动时自动建，不需要手写迁移脚本。
- 群图标用已有的 Pillow；群聊用已有的 chat/判断模型/记忆模型；没有判断模型时自动对话退化为轮换选人 + 硬上限，不会崩。
- 群表、群图标、群记忆按原设计**不进数据包**；没有新增 `.env`、外部服务或依赖。

---

## 5. 部署

部署方式和上游一致，见 [`docs/deploy.md`](docs/deploy.md)。摘要：

- 需要 Python 3.11+、Node.js、`uv`、npm；按 `docs/deploy.md` 的「准备」「部署」配 `.env`。
- 本 fork **没有新增 `.env` 项、外部服务、Python 包或 npm 包**。原有的 `EIDOLON_SCHEDULE`、记忆、朋友圈、信等开关照旧；四块新功能没有单独总开关。
- Windows 本地可以用仓库根目录的 `启动.cmd` / `停止.cmd`（`同步剧情.cmd` 只给维护者同步私有剧情库用）。
- 数据都在 SQLite（默认 `backend/data/eidolon.db`）和 `.env`；升级/换服务器前先按 `docs/deploy.md` 备份。
- 公开部署请保持 `EIDOLON_DEV_LOGIN` 关闭；开发登录只用于本机验收。

### 能不能只装其中一部分？

**不能作为「可勾选模块」安装。** 四个功能已经合在同一个后端/前端代码库里，本 fork 只支持整包部署。原因是共享文件和依赖：

- 工作群依赖工作笔记本/公告板（群聊提示词）和记忆归属（`Memories.for_group` / `mentions`）；只去掉记忆归属，群聊会编译/运行失败。
- 记忆归属改了数据包格式（第 6 版）和 `memory.py`；模板/排期改了 `assembly.py`、`database.py`、`api.ts`、`zh.ts`。
- 工作笔记本和周日历共用 `CharacterTabs` 组件。

如果只要其中一部分，只能从 `origin/main` 按提交顺序重放，并逐个解决共享文件冲突；这属于二次开发，不在本发布包的测试和保证范围内。可以按 `git log` 的提交组做，但**工作群不能单独只要、不要记忆归属**。如果确实需要，可以再单独整理「每块功能的最小 patch 组」并逐组跑测试。

## 6. 从旧库升级

1. **先备份数据库**（`deploy/db-backup.sh` 或你自己的备份方式）。本 fork 的记忆归属迁移会重建 `memories` 表。
2. 停服务，换成这个版本的代码/镜像，再启动。
3. 启动时会自动：
   - 重建 `memories` 表并回填 owner/source（旧行 id、条数、向量不变）；
   - 给 `weekly_jobs` 补 `user_id`/`template_id`/`minted`；
   - 给群表补 `stop_reason`/`background_color`/`current_session_id`/`session_id`/`about`，并给旧群建当前对话段；
   - 建 `job_notes`、`bulletin_notes`、`job_templates`、六张 `group_*` 表。
4. 启动后确认：旧对话/记忆/日程/群消息还在；设置里能看到「工作笔记本」「公告板」；记忆页按角色选人；日历能切周/月；工作群列表能打开旧群。
5. 这些操作只增列/建表/重建 `memories`，不删一对一对话、好感度、礼物或剧情库。

### 迁移影响范围（本项目：eidolon-sc-workshop）

| 部分 | 迁移方式 | 是否破坏性 |
| --- | --- | --- |
| `memories` | 重建表：旧表改名为 `memories_before_ownership`，按新 schema 建表，回填 owner/source，再建新唯一索引 | **是**：必须先备份；迁移后旧版本不一定能读 |
| `weekly_jobs` | `ALTER TABLE` 就地补 `user_id`/`template_id`/`minted` | 否 |
| `group_chats` / `group_messages` / `group_memories` | `ALTER TABLE` 补列；给旧群补当前对话段 | 否 |
| `job_notes` / `bulletin_notes` / `job_templates` / `group_*` 其余表 | `CREATE TABLE IF NOT EXISTS` | 否 |

**只有 `memories` 这一处是破坏性重建，对应代码是 `backend/src/eidolon/memory.py` 的 `_open`；其它部分都只是加列或建表。**

## 7. 数据包格式（第 6 版）

- `data_package.FORMAT = 6`，`MEMORY_OWNERS_SINCE = 6`。每条记忆多五个归属/传话字段：`owner_character_id`、`learned_via`（`told`/`relay`）、`heard_from_character_id`、`relay_depth`（0/1/2），以及仅供人看的 `owner_character_name` / `heard_from_character_name`。
- 导出原样带 owner/source/learned/heard/depth；导入按 `(user, owner, text)` 去重，跨主人的 `superseded_by` 忽略。
- 老包（格式 1–5）没有这些字段时回退为 `owner = source_character_id`、`learned_via="told"`、`heard_from=None`、`relay_depth=0`；格式 < 6 的包如果出现归属/传话字段，按坏包拒绝。
- 日程/模板、群消息/群记忆/群图标**不进数据包**（和上游设计一致）。

## 8. 已知限制

- 界面文案只有简体中文（`frontend/src/i18n/zh.ts`），没有 en/ja。
- 记忆传话概率在生产固定 25%，没有后台开关；测试通过显式 chance / monkeypatch 注入。
- 旧库的 `memories` 迁移是本 fork（`eidolon-sc-workshop`）里**唯一的破坏性迁移**：只重建 `memories` 表，不动对话、日程、群数据；升级前必须备份。迁移后的库旧版本不一定能读，回滚要连备份一起回。
- 日程/模板、群数据不进数据包；换部署时这两类数据要单独迁移数据库。
- 「同一时间段、同一工作的偶像偶遇」没有实现，仍在设想阶段。
- 群自动对话的「自然收尾」依赖判断模型；没有配置判断模型时只会轮换选人 + 硬上限，不会问收尾。
- 群成员只带自己亲口听过的一对一记忆；听说来的和别人的记忆本不会进群聊提示词。
- 本 fork 移除了个人的 `deploy/backup-local.ps1` 和 `备份.cmd`（它们硬编码个人 `G:\EidolonBackup` 并复制 `.env`）；请按 `docs/deploy.md` 配置自己的备份。
- 公开部署时请自己确认 `.env`、`characters/`、`corpus/` 的授权与隐私；不要把这些内容提交进公开仓库。

## 9. 不要提交的数据和素材

本仓库不应包含：

- `backend/data/`、任何 `*.db` / `*.db-wal` / `*.db-shm`、数据库导出/备份；
- `.env` 及任何真实密钥；
- `corpus/`（剧情原始数据，按 ADR-0003 不随仓库分发）；
- `characters/` 下你自己的私人角色配置/立绘/音色/背景等素材（上游已带的部分除外；新增素材不要提交）；
- 截图、录屏、`E:\AI\工作区` 下的验收图；
- `frontend/scripts/_accept-*.mts` 和任何一次性验收/迁移脚本；
- 任何用户的记忆、对话、群聊、群记忆、制作人档案或数据库副本。

## 10. 许可证

- 本项目是 **AGPL-3.0-or-later**。修改后通过网络提供给别人用，就要向这些用户公开修改后的源码。
- 通话立绘用的 Spine Runtimes 适用它自己的许可证，见 [`docs/adr/0009-spine-runtime-without-editor-license.md`](docs/adr/0009-spine-runtime-without-editor-license.md)。
- 剧情数据、角色音色和立绘素材不随仓库分发，也不要提交进公开仓库，见 [`docs/adr/0003-corpus-and-voices-stay-private.md`](docs/adr/0003-corpus-and-voices-stay-private.md)。

## 11. 测试与验收（2026-12-03）

- 后端完整回归：`pytest -q --basetemp=D:\_pytest_tmp` → **2946 passed, 22 failed**。22 个失败全部是通话/WebRTC 相关用例（`test_call*`、`test_live_config*`、`test_own_llm`、`test_own_speech_keys`、`test_she_hangs_up` 等），报错是 `wait_for2`/pipecat 的 `TimeoutError`；隔离复跑后 17 个直接通过，其余 5 个再跑通过 3 个，最后 2 个单独运行也通过。属于整包并发下的环境抖动，不是这四块功能的失败。
- 第 2 节指定记忆/数据包回归：78 passed（`test_memories.py`、`test_memory_management.py`、`test_memory_relay.py`、`test_shared_memory.py`、`test_data_package.py`）。
- 前端：`npm.cmd run test` **1585 passed**（99 个测试文件）；`npm.cmd run build` 通过；`scripts/check-discipline.sh` 通过。
- 全新数据库启动（:8011，独立测试库）：登录、设置、对话、记忆、日程、工作群、数据包导出检查 19/19 通过。
- 旧数据库副本（`eidolon-20261202-2302.zip`，迁移前）：`memories` 18 → 18，全部 owner=source、told、depth 0、heard 为空，18 条向量、0 条孤儿；旧对话 146 条、日程 32 条、群消息 84 条、群 2 个等条数不变；新表/新列自动创建。
- 数据包往返：第 6 版 owner/传话字段往返不丢（含 depth 1 和 2）；老格式 5 包回退为 owner=source、told、depth 0。
- Playwright 验收截图在 `E:\AI\工作区\fork-shots`（不提交进仓库）：工作笔记本、公告板、记忆选人/亲口/听说标记、清空一本不影响另一本、排期模板放置与保存、工作群列表/回合回复。

## 12. 发布

本 fork 的发布由维护者手动执行；仓库里不包含远程地址、镜像或 Release 配置。

### 三个词是什么意思

- **远程 tag**：推到 GitHub 上的「版本书签」，指向某一个提交。`git push fork v1.0.0-fork` 会把本地标签推上去。不推也能用分支部署，tag 只是方便别人找到「发布的是哪一版」。
- **Release**：GitHub 仓库页面上给某个 tag 配的说明页，可以写更新内容、挂下载文件。可选；不建 Release 不影响别人 clone 和部署。
- **GHCR / Docker 镜像**：把后端、前端和运行环境打包成 Docker 镜像，放在 GitHub 的容器仓库（GHCR）里，服务器直接拉镜像运行。本 fork 没有配置 CI 和镜像，**从源码按 `docs/deploy.md` 部署即可**；不做镜像不影响使用。

**最小发布**：建一个公开仓库，把 `release/fork` 推到 `main` 就够了。tag、Release、镜像都可以以后再补。

```sh
# 本地 tag 和 bundle（本包已生成）
git tag -l v1.0.0-fork
git bundle verify eidolon-sc-workshop-v1.0.0-fork.bundle

# 最小发布：由维护者手动执行（占位符换成自己的账号/地址）
git remote add fork https://github.com/<你的账号>/eidolon-sc-workshop.git
git push fork release/fork:main

# 可选：推 tag；想建 Release 时在 GitHub 网页上基于这个 tag 建
git push fork v1.0.0-fork
```

不要推送 `backend/data`、`.env`、`corpus/`、私人 `characters/` 或任何用户数据。
