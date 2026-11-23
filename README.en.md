# Zotero Word Citations

[简体中文](README.md)

Turn typed citations such as `[1]` and `[1, 2]` in a Word manuscript into live Zotero fields, and make the final reference list a Zotero bibliography field. The workflow checks references against Zotero records, validates the result, and saves a new DOCX alongside the original.

## Installation

You need Git, Python 3.9+, and Microsoft Word with the Zotero Word plugin for interactive verification. The Python scripts use only the standard library.

```bash
git clone https://github.com/YangZimerman/zotero-word-citations.git
cd zotero-word-citations
```

Run the commands below directly, or open the repository in Codex and ask it to follow [SKILL.md](SKILL.md). Provide the DOCX, the target Zotero library, and the CSL style. To export via the local API, enable communication with other applications on this computer in Zotero. An existing CSL JSON snapshot with genuine Zotero item URIs also works.

## Usage

1. Audit the manuscript and export the library. `user:0` selects the current personal library in the local API.
   ```bash
   python3 scripts/workflow.py audit --docx manuscript.docx --out audit.json
   python3 scripts/zotero_api.py --library user:0 export --out snapshot.json
   ```
2. Verify each original reference against its DOI or official URL, title, and authors. Prepare `verified.json` using the [evidence format](references/evidence.md). Each reference must match exactly one item. For missing items, preview the import plan, apply it only when authorized, and export a fresh snapshot. See the [API guide](references/api.md).
3. Start with a small DOCX that opens in Word before converting the full manuscript. Choose a CSL style available in Zotero and use a new output filename and working directory for each run. This example uses Vancouver.
   ```bash
   python3 scripts/workflow.py convert --docx manuscript.docx \
     --verified-json verified.json --snapshot-json snapshot.json \
     --style http://www.zotero.org/styles/vancouver \
     --out manuscript-zotero.docx --work-dir run-work
   ```
4. With Zotero running, open a copy of the output in Word. Run **Refresh**, test **Add/Edit Citation**, check that the bibliography updates, then save, reopen, and edit again. See the [usage guide](references/usage.md) for recording the result.

## Supported inputs

The tool handles comma-separated, bracketed numeric citations in the main document body, using numbers from 1 to 999. It expects one English heading named `References`, `Reference`, or `Bibliography` and consecutive reference numbers starting at 1. It supports citations spanning simple text runs and checks text, formatting, and objects before Word Refresh.

Citation ranges such as `[1–3]`, author-date or superscript citations, existing Zotero fields, and citations outside the main body are outside the supported scope. The workflow stops when it detects an unsupported structure or cannot match a reference uniquely. See the [input limits](references/limits.md). Use trusted DOCX files and keep manuscripts, library snapshots, and run reports outside the repository.

## Word verification status

A user previously confirmed Refresh, citation editing, and editing after saving and reopening on a small test made from a complete DOCX that opened in Word. That result applies to that sample. Each new output starts with `word_refresh_validation=not_run`. Record `passed_user_reported` only after the manual checks on that output.

`code_validation=passed` indicates that the program checked the document package and citation fields. All 36 offline tests pass in both standard and `python -O` mode. Those tests run without Word or a live Zotero library. Word integration across platforms still needs hands-on verification.

## Upstream and license

This project draws on the implementation in [Amaterasu-kura/zotero-word-citations](https://github.com/Amaterasu-kura/zotero-word-citations) for converting plain-text citations into live Zotero fields. It rewrites the reference matching and document validation workflows and adds integration with the Zotero local API.

The reference commit is `12f6877eb5f7bcbdfdd4b0b7386204badc91c547`. This project retains the upstream copyright notice and [MIT license](LICENSE).
