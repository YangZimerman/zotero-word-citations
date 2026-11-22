# 使用说明

## 对话调用

“使用 $zotero-word-citations 转换我提供的 DOCX，保留原文件，采用我指定的数字 CSL 样式。默认用 API/代码；先核验文献和小型测试，Word Refresh 由我完成。”

默认不执行 Computer Use。API 授权弹窗由用户手动点击；若 API 不可用，给出具体阻碍和待执行计划，不静默切换界面操作。

## Python 和路径

下列命令从 Skill 根目录运行；在其他目录使用脚本绝对路径即可。`python3` 表示宿主选定的兼容 Python 3.9+；Codex 桌面应替换成 workspace dependency loader 返回的运行时绝对路径。脚本路径不依赖论文位置，输出和工作目录由调用者指定。标准 CSL schema URL、OOXML 命名空间和默认 loopback API 端口是协议常量，不是文库身份。

所有文件名、文库参数均是示例，必须替换为当前任务输入；每次使用新的工作路径，不复用过期的映射或验证状态。

```bash
python3 scripts/workflow.py audit --docx manuscript.docx --out audit.json
python3 scripts/zotero_api.py --library user:0 export --out snapshot.json
```

`user:0` 是 Zotero 本地 API 的“当前个人库”别名。群组使用用户确认的 `group:<数字ID>`，不根据另一份文稿的 URI 推断文库；快照含 API 返回的真实 CSL id。已有 CLI 的导出也可作为 `--snapshot-json` 输入：既支持包含 `csl` 数组的快照，也支持纯 CSL 数组。

按 audit 的原文逐条核验；原 DOI 的证据可这样下载：

```bash
python3 scripts/doi_lookup.py --doi '原文中的完整DOI' --out doi-evidence.json
```

将核验结果整理为 `verified.json`，格式见 [evidence.md](evidence.md)。脚本不承担文献真实性的自动裁决。无歧义后，若用户要求将缺失条目导入：

```bash
python3 scripts/zotero_api.py --library user:0 import --verified-json verified.json --report import-plan.json
python3 scripts/zotero_api.py --library user:0 import --verified-json verified.json --report import-result.json --apply
python3 scripts/zotero_api.py --library user:0 export --out snapshot-after-import.json
```

若仍有待确认文献，给 import 只传已 verified 的子集文件；完整转换仍须全部文献唯一确认。先审阅 dry run 的计划；`--apply` 仅在用户已经授权导入时使用。Zotero 10 会弹授权窗口，选择 Allow 即可；导入按每批最多 50 条请求处理。拒绝、冲突、超时或部分成功时停止，先重新导出/对账，不重试整个批次。

## 转换

采用用户确认的完整 CSL 样式 URL；不要把这里的 Vancouver 示例当成每篇文稿的默认样式。样式必须在 Zotero 可用；若要求安装新样式，按用户授权和官方来源处理。

```bash
python3 scripts/workflow.py convert --docx manuscript.docx --verified-json verified.json --snapshot-json snapshot-after-import.json --style http://www.zotero.org/styles/vancouver --out manuscript-zotero.docx --work-dir run-work
```

当文库中本来已有全部文献时，直接使用 `snapshot.json`，不运行导入命令。该命令产生 `audit.json`、`refmap.json`、`itemmeta.json`、`unresolved.json` 和 `validation.json`。歧义/未匹配时抛错并保留清单，不产生新 DOCX。成功输出首先具有 `code_validation=passed`、`word_refresh_validation=not_run`。

生产前先执行小型测试。小型测试必须从 Word 可正常打开的完整包派生或由 Word 创建，不能把测试套件生成的最小 OOXML 夹具当作用户交付文件。

## Word 验证

1. 在 Microsoft Word 中打开输出副本，保持 Zotero 运行，点击 Zotero → Refresh。
2. 在组合引用中用 Add/Edit Citation 检查真实条目，增删一项，确认参考文献自动更新。
3. 保存、关闭、重开，再次编辑引用。
4. 用户确认这些检查并提供验证后的副本及证据后，记录独立状态：

```bash
python3 scripts/workflow.py record-word-check --validation-json run-work/validation.json --checked-docx manuscript-zotero-checked.docx --refresh --edit --reopen-edit --bibliography-update --evidence '用户对该输出的明确验证反馈或检查记录' --out word-check.json
```

记录命令只记录人工证据并确认副本仍含动态域，且原输出的 citationID 仍全部存在以绑定同一次转换；如果用户删除了整个引用位置或 Word 重建了 ID，停止自动记通过，需另行审计文稿来源。不会代替用户操作，也不会假称执行了 Refresh 或完成 Refresh 后的语义审计。Refresh 后的文字/格式可随 CSL 改变，不再套用转换前逐字相同的断言。原始结构验证报告保持不变；新记录包含嵌套的转换前报告和验证后哈希。

## 回归测试

```bash
python3 -m unittest discover -s tests -v
python3 -O -m unittest discover -s tests -v
```

测试不访问真实 Zotero，也不执行 Word、网络写入或真实文献导入。支持语法与拒绝边界见 [limits.md](limits.md)。
