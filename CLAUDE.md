# CLAUDE.md · 协作约定

> 给 **Claude Code 和人类协作者**共用。Claude Code 每次会话自动加载本文件。
> 仓库是什么、目录怎么分、什么能入 git —— 见 `README.md`。**本文件只讲「改动怎么提交」。**

---

## 提交流程：走 PR，不直接 push `main`

```bash
git switch -c <按内容命名的分支>      # 从 main 切
git add <...> && git commit           # 一个 commit 一件事
git push -u origin <branch>
gh pr create                          # 到这里停下，等人看过 diff
# review 通过 → 合并(rebase) → 删分支 → git switch main && git pull
```

日报和事实编年**不走这套手动流程**，由跑批自动提交，见下文「日报 PR」。

**为什么不直接 push main**：GitHub 上 `main` 挂着 ruleset `Branch Protection`，三条规则在生效 ——

| 规则 | 作用 |
|---|---|
| `pull_request` | 改动必须经由 PR（**批准数 = 0**：单作者库里 GitHub 不允许作者批准自己的 PR，留着 ≥1 会让每个 PR 永远卡在「等待批准」；PR 的价值在这里是 **diff 审阅面 + 变更记录**，不是不存在的第二双眼睛） |
| `deletion` | 禁止删除 `main` |
| `non_fast_forward` | 禁止对 `main` force push |

repo admin 能绕过，但**绕过不是流程** —— 直接 push 会返回 `remote: Bypassed rule violations`，那是警告不是许可。

**合并方式用 `rebase`**（三种都开着）。`main` 的历史**全线性、零 merge commit**，rebase 既保持线性、又保留「一个 commit 一件事」的粒度；`squash` 会把多 commit 压成一个，`merge` 会开始产生 merge commit。

---

## 🔴 分支必须短命 —— 这是本库的机制约束，不是洁癖

后台哨兵（launchd `com.investor.daily-news`，工作日 16:00 跑 `scripts/daily-news.sh`）**无条件往工作区写** `knowledge/daily/` 与 `knowledge/companies/`。跑完后这些产物会被另行提交到日报 PR（见下节），**但文件本身仍留在工作区**，直到那个 PR 合并、本地同步 —— 所以**你停在哪个分支，`git status` 里就有它们；别把它们 `git add` 进你的分支**，否则你的分支照样会吸收哨兵的产物。

长命分支会自动跑偏，不需要谁犯错：

> **实证**：`feat/tesla-build` 活了三天（2026-09-11 建 → 09-14 合），累积 9 个 commit，**只有 2 个跟特斯拉有关**，其余 7 个是 coinbase / circle / AGC / 云铝 / 华致 / google / 拼多多 / 日报。分支名到最后已经描述不了自己的内容。

纪律三条：

1. **一个分支一个主题**，开始新主题前先把上一个 PR 合掉
2. **同会话开、同会话合**，别过夜
3. 万一已经混进无关内容：**按主题拆开重提**，或在 PR 描述里如实列出实际包含什么 —— 别硬凑一个标题去盖它

分支命名按**内容本质**，不按工作流角色（`judgment/tesla-too-hard` ✅ / `feature-2` ❌）。

---

## 日报 PR：跑批自动提交

日报和事实编年**不再手动提交**。每次跑批结束，`scripts/daily_pr.py`（本机专属，不入 git）自动做两件事：

1. 用临时索引把日报（`knowledge/daily/<日期>.md`）和改动过的事实编年（`knowledge/companies/<公司>/<年>.md` 或 `<年-月>.md`）做成一个 commit。基准是 `origin/main`；已经开着一个日报 PR 时，就接在它的分支上。**不动当前分支、暂存区和工作区。**
2. 经 HTTPS 推到 `daily/from-<首日>` 分支，建或更新 PR（标题、描述自动生成），**只停在 PR，不合并**。

规矩：

- **同一时间只开一个日报 PR。** 没合并之前，之后每天往里加一个 commit；合并照常用 rebase。别手动提交日报和编年，也别另开日报 PR —— 开着两个时脚本会停手报警。
- **合并后本地同步**：工作区里还留着同样的文件，`git pull` 会被拒。跑 `/usr/bin/python3 scripts/daily_pr.py sync`（下次跑批开工前也会自动跑）。它只在当前分支是 `main`、暂存区为空、工作区的哨兵文件已包含 `main` 上的改动时才快进，工作区里还没进 `main` 的行原样保留；条件不满足就不动、告警。
- **提交前的拦截**：新增内容含本机路径、用户名、邮箱或密钥特征的文件不提交；文件在 `main` 上被别的 PR 改过、而工作区版本没有这些改动的，也不提交。两种都记进 `knowledge/daily/_logs/ALERT.log` 并弹桌面通知，文件留在工作区等人处理。
- 跑批失败的那天不自动提交，产物在下次成功跑批时一并提交。日志：`knowledge/daily/_logs/pr-<日期>.log`。

---

## 开工前的一次性检查

**账号与传输协议按环境而定** —— 不同机器可能用不同 GitHub 账号、不同协议（SSH / HTTPS）。本文件**不规定用哪个**，只规定开工前要做的**检查动作**。

要检查的原因：**`git push` 通 ≠ `gh` 能建 PR**。两者是各自独立的身份 —— `git` 用 remote 配的协议与凭证，`gh` 用它自己的 OAuth token。二者可以分属不同账号，而这种割裂平时不暴露，**只在建 PR 那一刻才炸**。

每换一个环境先跑一次，两条都过才开工：

```bash
gh repo view --json nameWithOwner,viewerPermission   # 期望 WRITE 或 ADMIN
git push --dry-run                                   # 确认传输通道通
```

任一条不过，先解决，别等 commit 完了才发现推不上去：

- `viewerPermission` 是 `READ` → `gh auth login` 换成对本仓库有写权限的账号（多账号可共存，`gh auth switch` 切换）
- `git push` 不通 → 换协议或修网络。**用 SSH 还是 HTTPS 是环境的事，不是仓库的约定**；凭证被本机钥匙串/helper 抢走也归此类

---

## 落盘纪律（详见 README，此处只列最容易踩的）

- **任何含本机绝对路径（`/Users/<用户名>/...`）或个人密钥的内容都不入库。**
- 源档（`report/`、`finance/**/年报季报/`）、机器专属自动化（`daily-news.sh`、`daily_pr.py`、`.plist`）、工作文件（`*-DRAFT.md`、`READING_STATE.md`）一律不入 git。
- 新增大类文件前拿不准 → 先 `git status` 看一眼会带进什么。
