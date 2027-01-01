# Read-only collaboration adapters / 协作资料接入

Today: local normalized JSON only; the format below is our independent contract, not Feishu or DingTalk API response format. All sample documents are fictional. An authorized admin must export only records that a current user can access.

    {"workspace":"demo","provider":"feishu","documents":[
      {"id":"document-01","title":"Synthetic page","text":"Authorized text","locator":"feishu://demo/document-01","version":"synthetic-v1"}
    ]}

Use provider "dingtalk" for DingTalk with matching URI scheme. --workspace must match the export. The adapter validates workspace, provider, ID, required fields, file size, no duplicate IDs. It is read-only. Do not upload internal documents to a public repository. Do not use employee chat exports unless allowed.

## Future live connectors — not implemented

1. Register an approved enterprise application; obtain organization admin approval and use vendor's current official read-only APIs. Do not request messaging write scopes.
2. Fetch only authorized wiki/doc scopes as the current user or explicitly authorized app, enforce ACL before indexing and at retrieval, match organization and workspace identity.
3. Normalize immutable IDs, revision, permitted excerpt, retrieval timestamp and canonical link. Keep access tokens in a supported secret store; never include in source, fixtures, logs or package.
4. Handle pagination, quotas, retries, deletion and permission revocation; revalidate source access and revision before displaying evidence.
5. Acceptance gate: real sandbox credentials provided by an authorized admin, mock and integration tests of cross-tenant reads, revoked permission, pagination, API failures, refresh, and source-link validity. No live connection should be advertised until this gate passes.
6. For future LLM mode: provider opt-in, approved data processing boundaries, prompt-injection controls, redacted logs, structured outputs, validated evidence IDs and human decision gates.

No vendor API endpoints or permission names are asserted here because the MVP does not use them and a live implementation must verify current official documentation.
