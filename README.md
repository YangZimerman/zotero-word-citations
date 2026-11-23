# Zotero Word 动态引用转换

[English](README.en.md)

把 Word 稿件中手打的 `[1]`、`[1, 2]` 转为可用 Zotero 编辑和刷新的引用域，并将文末参考文献表纳入动态书目域。工具先核对文献与 Zotero 条目，再验证并另存为新的 DOCX，保留原稿。

## 安装

需要 Git、Python 3.9+，以及用于最终验证的 Microsoft Word 和 Zotero Word 插件。Python 脚本只使用标准库。

```bash
git clone https://github.com/YangZimerman/zotero-word-citations.git
cd zotero-word-citations
```

可直接执行下列命令，也可在 Codex 打开仓库并请它按 [SKILL.md](SKILL.md) 转换。请提供 DOCX、目标 Zotero 文库和所需 CSL 样式。使用 Zotero 本地 API 导出时，在 Zotero 设置中允许本机其他应用通信。已有带真实 Zotero 条目 URI 的 CSL JSON 快照也可以直接使用。

## 使用

1. 审计原稿并导出文库。`user:0` 指本机当前个人文库。
   ```bash
   python3 scripts/workflow.py audit --docx manuscript.docx --out audit.json
   python3 scripts/zotero_api.py --library user:0 export --out snapshot.json
   ```
2. 逐条核验原参考文献的 DOI 或官方 URL、题名和作者，按照[证据格式](references/evidence.md)整理成 `verified.json`。每条文献须唯一匹配。缺失条目可先按 [API 说明](references/api.md)预览导入计划，经授权后导入并重新导出快照。
3. 先用一个能在 Word 中打开的小样本测试，再转换正式稿。选用 Zotero 中可用的 CSL 样式，并为每次运行指定新的输出文件和工作目录。以下以 Vancouver 为例。
   ```bash
   python3 scripts/workflow.py convert --docx manuscript.docx \
     --verified-json verified.json --snapshot-json snapshot.json \
     --style http://www.zotero.org/styles/vancouver \
     --out manuscript-zotero.docx --work-dir run-work
   ```
4. 在 Word 中打开输出副本，保持 Zotero 运行。执行 **Refresh**，通过 **Add/Edit Citation** 测试编辑，检查书目更新，然后保存、重开并再次测试编辑。操作和记录命令见[使用说明](references/usage.md)。

## 支持范围

支持正文中由英文逗号分隔的数字方括号引用，编号为 1–999。文末需有唯一的英文标题 `References`、`Reference` 或 `Bibliography`，文献从 1 开始连续编号。支持跨简单文字 run 的引用，并校验刷新前的文字、格式和对象。

引用范围（如 `[1–3]`）、作者年份制、上标、已有 Zotero 动态域及正文之外的引用不在支持范围内。遇到无法唯一匹配的文献或识别出的不支持结构时，流程停止。完整条件见[支持与拒绝边界](references/limits.md)。请处理可信来源的 DOCX，并将论文、文库快照和运行报告留在仓库外。

## Word 验证状态

历史小样本使用了 Word 可正常打开的完整 DOCX，用户确认 Refresh、编辑引用以及保存重开后再次编辑成功。这项记录仅适用于该小样本。每份新输出都从 `word_refresh_validation=not_run` 开始。只有针对该输出人工完成检查后，才可记录 `passed_user_reported`。

`code_validation=passed` 表示文档包和引用域通过程序校验。当前 36 项离线测试均通过，覆盖普通与 `python -O` 模式。离线测试不运行 Word 或连接真实 Zotero，各平台的 Word 集成仍需实测。

## 上游与许可证

本项目参考了 [Amaterasu-kura/zotero-word-citations](https://github.com/Amaterasu-kura/zotero-word-citations) 的 Zotero 动态域转换实现。在此基础上，本项目重写了文献匹配和文档校验流程，并新增 Zotero 本地 API 接入。

参考提交为 `12f6877eb5f7bcbdfdd4b0b7386204badc91c547`。本项目保留上游版权声明和 [MIT 许可证](LICENSE)。
