# eidolon-sc-workshop

**成为小偶像们更好的工作伙伴。**

Eidolon-SC 的玩法 fork，基于上游 [Sallyn0225/eidolon-sc](https://github.com/Sallyn0225/eidolon-sc) 的 **v0.5.4**（`da5dca86`）。

保留上游的 28 位偶像、语音/文字对话、剧情回忆、通话、朋友圈、礼物等能力，新增四块和工作、记忆有关的玩法：**工作笔记本与公告板**、**记忆归属与 25% 传话**、**自定义工作模板与每人独立排期**、**2–10 人工作群**。

> [!NOTE]
> 非官方粉丝作品，角色由 AI 扮演，与版权方无关。许可证是 **AGPL-3.0-or-later**。剧情数据、角色音色和立绘素材不随仓库分发。

[四项新玩法](#四项新玩法) · [玩法示例](#玩法示例) · [部署](#部署) · [从旧库升级](#从旧库升级) · [上游与致谢](#上游与致谢)

---

## 四项新玩法

### 个人工作笔记本 + 公告板

每位偶像一本工作笔记本；同一制作人的所有角色共用一块公告板。

- **严格主题命中**：聊天时用户的话里原样出现主题，才会读取那一条；不做向量检索、不做近义匹配。一个回合最多读取 **3 条笔记本 + 3 条公告**（合计最多 6 条），主题长的优先。
- **上限**：每位角色最多 200 条笔记，公告板最多 200 条；单条正文最多 4000 字，主题最多 60 字。主题相同的保存会覆盖，不新增。
- 笔记支持新建、编辑、删除、复制到其他角色；公告板所有角色共用。

### 新的记忆取代与 25% 传话

每条记忆有主人：首位生成这份记忆的那位偶像。角色只检索、只取代自己的记忆；清空自己的记忆不影响别人的记忆。

- **写入时传话**：新记忆有 **25%** 的概率传给另一位角色；**60% 同组合、40% 组合外**，排除已持有人和传话的人。听说的人可以再传一手，每一跳各自独立 25%，一条记忆最多 **3 位持有人**（A→B→C）。
- **听说的是快照**：之后原话更新不会自动同步；B 只知道是听 A 说的，C 只知道是听 B 说的。设置页每条标「亲口」或「听说自 X」。
- **固定种子实测**（以真乃为起点、编号 0–999）：首跳 24.8%，首跳目标同组合 58.5%；最终 1 人持有 75.2%、2 人 18.6%、3 人 6.2%（2 人以上合计 24.8%）。

### 自定义工作模板 + 每人独立排期

- **工作模板**：制作人自己写工作（名字、说明、类别、占几段、给哪些角色），按用户存，不写进 `characters/jobs.toml`；可以反复取用，同一周排多份。
- **每人一张表**：每位角色有自己的周排期；同一时间段不同角色可以各排一项，同一角色同格仍冲突。删除模板不影响已经排进日程的块。
- **开始前可改**：工作开始前可以改期或撤下，开始后锁定；月历格子按角色显示小圆点，点日期在下栏看明细。
- **她怎么知道**：她只被告知制作人给她排的、本周和下周已保存的工作；**日程直接进提示词，不需要用户原样说工作主题**。主题严格命中只用于工作笔记本和公告板。

### 工作群

- **2–10 位角色**的群聊，和一对一完全分开；群名、群图标、聊天背景色可以自定义。
- **回合制**：制作人说一句，按相关度选 1–2 位成员各回一句后停下。
- **自动对话**：默认每 20 秒一句、每话题上限 12 句；可在 5–120 秒、4–40 句之间调。判断模型认为自然收尾、没人接话、达到上限都会停，并在页首写原因。
- **群记忆**：每个群一套，记关于制作人的事和成员自己说过的持久事实、计划、关系；群内共享，取代只在同一主人的记忆之间发生。她在群外只在这句话提到相关人名/关键词时想起自己的群记忆，不用别人的。
- **群成员的一对一记忆**：只带自己**亲口听过**的一对一记忆进群，不带听说来的，也不带别人的记忆本。
- 支持新对话/历史对话；群消息不写进一对一对话，不改一对一好感度。

---

## 玩法示例

以下截图来自实际使用：先写/排，再在对话里看她的反应。示例角色为緋田美琴与斑鳩ルカ。

### 公告板：写下的事，她随时能想起

| 公告板 | 对话 |
| --- | --- |
| <img src="docs/images/fork/usage/bulletin-edit.webp" width="360" alt="公告板写棉花娃娃"><br><sub>写一条「棉花娃娃」</sub> | <img src="docs/images/fork/usage/bulletin-chat.webp" width="300" alt="对话里接住棉花娃娃"><br><sub>对话里她意识到这是公告版上的消息，还聊到自己被做成玩偶的感觉</sub> |

### 自定义工作：排进日程，她就会记下

| 工作模板 | 她的周排期 | 对话 |
| --- | --- | --- |
| <img src="docs/images/fork/usage/schedule-template.webp" width="280" alt="新建更新SNS模板"><br><sub>新建「更新SNS」，给斑鳩ルカ</sub> | <img src="docs/images/fork/usage/schedule-ruka.webp" width="280" alt="排进周四上午"><br><sub>排进周四上午；同一周还有 ∑Desire 的练习</sub> | <img src="docs/images/fork/usage/schedule-chat.webp" width="240" alt="对话里提到更新SNS"><br><sub>提到「明天要更新SNS」，她会自然搭话</sub> |

### 组合应用：∑Desire 的笔记、群设置与群聊

| 工作笔记本 | 群设置 | 群聊 |
| --- | --- | --- |
| <img src="docs/images/fork/usage/notebook-desire.webp" width="280" alt="∑Desire 的工作笔记"><br><sub>把组合设定写进笔记本</sub> | <img src="docs/images/fork/usage/group-settings.webp" width="280" alt="∑Desire 群设置"><br><sub>6 人工作群，自动对话打开</sub> | <img src="docs/images/fork/usage/group-chat.webp" width="280" alt="∑Desire 群聊"><br><sub>群里按各自性格接话</sub> |

### 记忆：亲口讲与听人说

<p align="center">
  <img src="docs/images/fork/usage/memory-list.webp" width="720" alt="记忆列表：亲口、已被取代、清空这一本">
</p>
<p align="center"><sub>每条标「亲口」或「听说自 X」；「清空这一本」只清当前角色那一本</sub></p>

---

<details>
<summary>更多界面截图（设置页与排期）</summary>

<p align="center">
  <img src="docs/images/fork/notebook.png" width="720" alt="工作笔记本：每位角色一本">
</p>
<p align="center"><sub>工作笔记本：每位角色一本，主题原样命中</sub></p>

<p align="center">
  <img src="docs/images/fork/bulletin.png" width="720" alt="公告板：所有角色共用">
</p>
<p align="center"><sub>公告板：同一制作人的所有角色共用</sub></p>

<p align="center">
  <img src="docs/images/fork/memories.png" width="720" alt="记忆：亲口与听说自">
</p>
<p align="center"><sub>记忆：每条标「亲口」或「听说自 X」</sub></p>

<p align="center">
  <img src="docs/images/fork/schedule.png" width="720" alt="美琴的一周排期">
</p>
<p align="center"><sub>每人独立排期：21 格排满，练习 15 格；另有电视节目录制、杂志封面摄影、广播节目、个人直播、录音和粉丝握手会</sub></p>

<p align="center">
  <img src="docs/images/fork/month.png" width="720" alt="月视图：按角色显示的小圆点">
</p>
<p align="center"><sub>月视图：按角色显示小圆点，点日期看明细</sub></p>

<p align="center">
  <img src="docs/images/fork/workgroup.png" width="720" alt="工作群：回合制回复">
</p>
<p align="center"><sub>工作群：说一句，1–2 位成员各回一句后停下</sub></p>

</details>

---

## 上游原有功能

保留上游的通话、语音、剧情回忆、朋友圈、礼物、成就、酒吧等能力。完整说明见 [上游 README](https://github.com/Sallyn0225/eidolon-sc#readme)；本 fork 的差异和实现细节见 [FORK.md](FORK.md)。

## 部署

按 [docs/deploy.md](docs/deploy.md) 从源码部署。没有新增 `.env` 项、外部服务或依赖；Windows 可用仓库根目录的 `启动.cmd` / `停止.cmd`。

公开部署请保持 `EIDOLON_DEV_LOGIN` 关闭；开发登录只用于本机验收。

## 从旧库升级

**先备份数据库。** 唯一的破坏性迁移是 `memories` 表重建（`backend/src/eidolon/memory.py` 的 `_open`），只影响记忆表，不动对话、日程、群数据；其它表只加列或自动建表；数据包格式升到第 6 版。详见 [FORK.md](FORK.md)。

## 已知限制

- 界面文案只有简体中文（`frontend/src/i18n/zh.ts`），没有 en/ja。
- 日程/模板、群消息/群记忆/群图标不进数据包；换部署时这两类数据要单独迁移数据库。
- 群自动对话的「自然收尾」依赖判断模型；没有判断模型时只会轮换选人 + 硬上限。
- 「同一时间段、同一工作的偶像偶遇」没有实现，仍在设想阶段。
- 没有提供 Docker/GHCR 镜像，按 [docs/deploy.md](docs/deploy.md) 从源码部署。

## 上游与致谢

本 fork 基于 [Sallyn0225/eidolon-sc](https://github.com/Sallyn0225/eidolon-sc) 的 **v0.5.4**（`da5dca86`）。

感谢上游作者与所有贡献者。本仓库是**非官方 fork**，与上游作者无隶属关系；上游不接 Pull Request，玩法在各自 fork 中维护。如果你喜欢这个项目，也请给上游仓库点一个 Star。

- **上游仓库**：https://github.com/Sallyn0225/eidolon-sc
- **上游 README**：https://github.com/Sallyn0225/eidolon-sc#readme
- **社区玩法列表**：https://github.com/Sallyn0225/eidolon-sc/blob/main/docs/community-forks.md

## 许可证与第三方素材

- 本项目按 **AGPL-3.0-or-later** 发布，见 [LICENSE](LICENSE) 与 [LICENSING.md](LICENSING.md)。
- 通话立绘使用的 Spine Runtimes 适用它自己的许可证；酒吧使用的 VA-11 HALL-A 素材、像素字体也各有许可证，详见 [LICENSING.md](LICENSING.md)。
- 剧情数据、角色音色和立绘素材不随仓库分发，也不要提交进公开仓库（[ADR-0003](docs/adr/0003-corpus-and-voices-stay-private.md)）。

---

**本仓库不包含任何用户的记忆、对话、群聊或数据库副本。**
