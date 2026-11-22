---
name: zotero-word-citations
description: 将 Word DOCX 正文中的纯文本数字方括号引用转换为真正的 Zotero 动态引用和参考文献域，包含 DOI/题名/作者核验、唯一匹配、API 导入及格式与语义校验。用于纯文本引用转换，不用于重连已有动态引用、作者年份制或普通文献综述检索。
---

# Zotero Word 动态引用转换

优先使用 Zotero API、CLI 和代码，默认不使用 Computer Use；不要为获取 API 授权自动点击界面。路径、编号映射、item key 和库身份全部从当前任务输入或真实 API 响应取得。脚本只有 Python 标准库依赖；在 Codex 桌面中通过 workspace dependency loader 取得 Python。不要安装依赖或修改全局配置来迁就脚本。

## 执行流程

1. 读 [使用说明](references/usage.md)。先 `workflow.py audit` 盘点输入、References、引用语法与文件哈希。只处理数字方括号与英文 References/Reference/Bibliography 标题；范围、分号等不支持的语法必须报告并停止，不能自动扩展后悄悄继续。
2. 获取完整真实 Zotero CSL 快照。优先已有可用 CLI/连接器；否则用 `zotero_api.py export` 读取用户明确指定的文库。不要直接读取或修改 SQLite。
3. 根据原文 DOI 向注册机构查证，再比较题名和原文列出的作者。`doi_lookup.py` 只取原 DOI 的证据，**不会自动标记核验成功**。注册元数据缺字段、标识不一致时用出版方/作者机构补证；无 DOI 文献可用官方网页 URL、题名和机构作者确认。不得猜 DOI、把检索结果当唯一证据，或仅靠题名包含率选“最佳候选”。核验记录见 [证据格式](references/evidence.md)。
4. 未匹配或多个候选时输出待确认清单并停止整个 DOCX 转换。只有用户明确要求导入或修改文库时才执行写操作；先用 API 命令的默认 dry run 生成具体计划，再按授权范围 `--apply`。遵守 [本地 API 授权及失败处理](references/api.md)。不自动删除、合并或重建重复条目。
5. `workflow.py convert` 要求完整独立核验证据、快照、显式 CSL 样式和新的输出/工作路径。内部重新唯一解析、注入、独立验证后才发布新 DOCX；原文件及已有输出不可覆盖。先制作一个基于 Word 可正常打开的完整 DOCX 包的小型测试，成功后处理正式稿；单元测试的最小包不能作为 Word 兼容性测试文件。
6. 保持正文、标题、图表、脚注、尾注、批注、节结构及所有原格式。原可见引用文字保留在域结果中；文末原 References 纳入单个动态参考文献域，Refresh 时由 Zotero 重新生成。不要为视觉美化改写正文或移除标黄/红色。遇到复杂 XML 上下文按 [边界与拒绝条件](references/limits.md) 停止，不静默跳过。
7. 代码验证通过后，用可用文档渲染工具渲染**副本**，逐页检查。渲染器不得保存或回写交付 DOCX；报告同页数/文字对应和局部像素差异，不宣称动态域加入后必然逐像素一致。
8. 交付新 DOCX、映射、未匹配/异常清单和报告。报告原文件哈希、引用位置数、引用项次数、独立文献数、参考文献域数、格式/对象保留结果，以及下述两个状态。Word 操作默认交给用户，不自动 Refresh。

## 两个独立验证状态

- `code_validation=passed`：只表示 ZIP/XML、复杂域、唯一 citationID、原编号与 item URI、原 DOI/URL/题名、嵌入元数据、文字和格式/对象比较通过。不是 Word 集成通过。
- `word_refresh_validation=not_run`：每个新输出的默认值。只有用户对**该输出**确认 Refresh、Add/Edit Citation、参考文献增删更新、保存重开后编辑全部成功，才可用 `record-word-check` 记录 `passed_user_reported`，附证据和验证后副本哈希。不能将小型测试通过自动转记为正式稿通过；不能把程序执行未报错当成用户验证。

## 脚本及维护

- `workflow.py`：audit / convert / record-word-check。
- `resolve.py`、`inject.py`、`verify.py`、`zcommon.py`：复用已验证的修复版，并加入可移植输入、保守拒绝和回归保护。优先用 workflow 包含的完整验证，不绕过验证单独交付注入结果。
- `zotero_api.py`：本地 API 导出、显式授权导入和单条字段 patch；不持久化密钥。
- `doi_lookup.py`：原 DOI 的 Crossref 证据下载；不猜测、不自动判定。
- `tests/test_regression.py`：离线合成夹具回归测试，不连接 Zotero、不打开 Word、不使用真实论文数据。运行命令见使用说明。

修改脚本后运行全部回归测试、Skill frontmatter 检查；涉及域语义或 Word 兼容性的改动，应重新做小型 Word 测试，并重置相应验证状态。上游许可证及来源见 `LICENSE` 和 [实现与验证范围](references/implementation.md)。
