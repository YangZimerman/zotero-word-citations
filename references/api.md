# API 与写入授权

优先已有可用 CLI/插件，读操作无副作用。若 CLI 只支持本地只读，使用本 Skill 的标准库 API helper，不要求改用 Computer Use，也不直接操作数据库。

[官方 Zotero 本地 API 文档](https://www.zotero.org/support/dev/web_api/v3/local_api)说明：Zotero 7+ 可读，Zotero 10+ 可写。设置中需启用允许本机其他应用通信。helper 仅允许 loopback HTTP `/api/`，禁用代理并拒绝 HTTP 重定向。不要端口转发。写入前检查实际本机版本及 API 能力，不能仅凭安装包存在就声称可用。

读响应返回 Zotero-Server-ID；写入包含相同服务器 ID。PATCH 使用刚读取的对象版本 If-Unmodified-Since-Version。创建使用随机 write token，按 50 条以内批次发送。服务器或版本变更、HTTP 401/403/412/429、网络超时、部分成功均停止并报告；先重新导出核对实际成功的条目，再决定下一次请求，禁止盲重试。

`POST /api/local/authorize` 会显示应用名和 Allow / Always Allow / Deny。人类用户点击 Allow 足以满足一次写操作；本 Skill 不自动点击或要求永久授权。授权响应中的密钥只留内存，不打印、不写配置、不写报告、不向远程主机传输。请求写入的应用授权不等于用户授权某项库变更：导入/修改的内容和范围仍须由用户请求支持。`--apply` 只是执行开关，不替代用户授权。

`zotero_api.py patch --item-key <从API取得的key> --patch-json patch.json --report repair.json` 默认生成具体计划。用户已授权该修正后加 `--apply`；在任何写入前以独占创建方式预留可写报告，并持久化 before/计划；写入进行中记录 write_in_flight_reconcile_if_interrupted，成功后回读目标字段且检查其他字段不变。回读失败同样记录 stopped_reconcile_before_retry，不当成未写入而重复提交。可修改字段由脚本中的 `PATCH_TEXT_FIELDS` 和 `creators` 明确列出。书目字段使用字符串，`creators` 使用数组，每项包含字符串 `creatorType`，以及机构 `name` 或个人 `firstName` 和 `lastName`。Zotero 根据条目类型校验字段和作者角色。

本地 key 不做逐文库权限细分，因此只请求本次授权，不持久化。helper 的 import 支持 journalArticle、bookSection、webpage；其他类型先停下评估元数据映射，不自动降级为期刊文章。导入时对已有 DOI/URL 条目先比唯一性与作者/题名，存在冲突则停止，不自动更新已有条目。
