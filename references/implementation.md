# 实现来源与验证范围

复用本任务修复后的 resolve.py / inject.py / verify.py / zcommon.py；最初参考项目为 [Amaterasu-kura/zotero-word-citations](https://github.com/Amaterasu-kura/zotero-word-citations)，审查版本 `12f6877eb5f7bcbdfdd4b0b7386204badc91c547`，保留其 MIT 许可证。

原任务验证过：API 导入及回读、团体作者补全、完整 DOCX 包上小型和正式数字引用域注入、结构与语义比较、格式和视觉检查；用户确认小型测试的 Word Refresh、再次编辑、保存重开后编辑正常。该历史说明不携带论文路径、具体条目、映射或文库身份，也不授权未来任务的写操作。

本次通用化保留原转换策略，移除机器特定路径/数据；另外加入 Unicode 规范化、完整 ZIP/XML 检查、临时文件验证后无覆盖发布、保守拒绝未验证上下文、API dry-run 和独立 Word 状态记录。这些新增部分由离线合成测试覆盖，不冒称每个分支都已在真实 Word 或每个平台/API版本上实测。

生产脚本不依赖 Python assert 进行安全或完整性检查，在 `python -O` 下仍执行。合成单元测试不调用网络、真实 Zotero 或 Word；最小测试包只验证 OOXML 转换，不能证明 Word 兼容性。

## 封装版验证结果

离线回归共 32 项，普通模式与 Python -O 模式均全部通过。独立前向审查已复测主题部件、跨 run 残留引用、Word 记录串稿防护和 API 写入/回读失败日志；未发现本轮范围内阻止交付的问题。此结果只代表代码与文档包校验，不代表通用化后的每种 Word 环境已完成 Refresh 验证。
