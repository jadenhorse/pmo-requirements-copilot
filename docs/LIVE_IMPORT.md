# Optional authorized document import (contract-tested, not live-validated)

Offline Wiki + normalized exports remain the default. These optional read-only adapters help a developer import **one exact document ID** that they have legitimate access to, and then feed the normalized JSON to the existing PMO workflow. No real credentials, provider responses or company data were used in testing.

- **Feishu**: the official Docx raw-content GET endpoint is used on an explicit Docx ID. For a Wiki document, obtain the authorized `obj_token` through the official Wiki node API, and use it as `document_id`. Operator must grant the least necessary read scopes and document permission. The adapter does not acquire tokens, crawl spaces, or follow redirects. Set `FEISHU_READ_TOKEN` in your protected local environment (never paste it into code, arguments or GitHub); output is local JSON. The current response schema and permissions require real tenant integration verification before deployment. [Feishu Docx overview](https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/docx-overview)

    python -m pm_agent.live_connectors feishu --workspace myws --doc-id DOC_ID --allow-id DOC_ID --title "Approved business doc" --output feishu-import.json

- **DingTalk**: install and authorize the official `dws` Workspace CLI independently in your own environment. This adapter issues the documented `dws doc +fetch --node <ID> --format json` read command, never auth/setup/write commands. Only an explicit Markdown/content string in the returned object is accepted; unknown provider response shapes fail closed and can be supported after a real integration trial. [DingTalk doc fetch guide](https://github.com/DingTalk-Real-AI/dingtalk-workspace-cli/blob/main/skills/multi/dingtalk-doc/references/doc/doc-read.md)

    python -m pm_agent.live_connectors dingtalk --workspace myws --doc-id NODE_ID --allow-id NODE_ID --title "Approved business doc" --output dingtalk-import.json

Only the operator can approve IDs and choose the output; the module rejects unlisted IDs and uses no shell interpolation. Imported content is readable private data; do not put it in public repositories, send it to a remote planner without permission, or treat a label as production authorization. CLI and provider mocks verify request forms and error handling, not real API response compatibility. No live API calls were made.
