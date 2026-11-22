# 独立核验证据与元数据

`workflow.py audit` 导出的 references 数组包含 `number`、`entry`、提取的 DOI 和 `status=unverified`。原 `entry` 必须原样保留；resolve 重新提取后精确比较，防止误用另一份论文的映射。

核验后每条至少包含：

| 字段 | 要求 |
|---|---|
| number | 当前 DOCX 原编号；不可复制其他文稿编号映射 |
| entry | audit 的原始文献字符串，不改写 |
| status | 证据足够且唯一时才填 verified，否则 pending/unverified |
| source | 已实际访问的 DOI 注册机构/出版方/官方机构证据 URL |
| supplementary_source | 可选，补证作者、副标题或 DOI 差异的页面 |
| reason | 匹配依据及任何元数据差异，不省略冲突 |
| import_csl | 确认的 CSL 对象，至少 type、title、完整 author，以及 DOI 或官方 URL；不预设 Zotero id |

不能仅凭 `status` 字段认为已查证。执行 Skill 的 agent 负责阅读来源，确认 DOI、题名和原文列出的作者一致；缺失作者或副标题应补证，非自动降低阈值。完整作者按核验来源录入，团体作者使用 `{"literal": "机构或协作组名"}`；个人使用 family/given，姓氏冠词可用 non-dropping-particle。不要把 Crossref `name` 团体作者转为空对象。

DOI 不区分大小写；若注册机构将原 DOI 重定向到另一标识，不自动认定等价，使用出版方明确证据并记录。不能因另一个 DOI“看起来更合理”而改写原文 DOI；有实质冲突则暂停并让用户确认/修正文献后重新 audit。

网页没有 DOI 时不补 DOI。验证完整官方 URL、题名/周期/组件、机构作者，并记录实际来源；accessed 沿用用户已给日期或当次实际访问日期，不能编造。已验证书目证据应保留注册响应，勿只保留最终 item key。

快照里的 CSL id 必须由 Zotero API 返回，例如用户库或群组库的 item URI；resolve 不从文档全局命名空间拼 key。相同 DOI/URL 多个候选即停止，即使其中一个题名得分更高。题名与全部作者经 Unicode 规范化、冠词归并后仍必须一致；未唯一确认的文献进入 unresolved.json，不产生部分转换 DOCX。
