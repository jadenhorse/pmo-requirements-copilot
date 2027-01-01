# 企业机器人 / Enterprise bot gateway (v0.3 candidate)

这是**企业自建应用机器人**，不是只会单向发通知的群自定义 webhook。两个适配器分别通过官方 Feishu Python SDK 长连接和 DingTalk Stream SDK 接收消息，使用同一套 PMO 决策工作流回复到原消息/原会话。无需公网入站 Webhook、无需为本地核心接入付费大模型。运行主机仍需要能访问平台服务；生产部署必须经过企业审核。

## 1. 飞书开放平台

1. 在 [飞书开发者后台](https://open.feishu.cn/app) 创建企业自建应用，启用机器人能力；限定测试人员和可见范围。
2. 在权限与事件设置使用 `im.message.receive_v1`，只申请接收机器人单聊、群中 @ 机器人、以及以应用身份回复消息所需的最小权限。**不要申请读取关联群全部消息**。
3. 选择长连接接收事件，保存企业 App ID/Secret 到受保护的运行环境。启动服务建立长连接，再保存订阅和发布测试版本。具体页面以平台说明为准。
4. 私有配置填该租户的 tenant_key、已授权的 chat_id、sender open_id；若加入测试群（kind=group），还需应用机器人的 open_id。必须确保该会话全体成员有权看所加载的知识库。没有匹配的授权条目，不接收、不回复。

```bash
python -m pip install '.[feishu-bot]'
# 通过部署环境 secret store 注入 FEISHU_APP_ID、FEISHU_APP_SECRET，绝不写入仓库
python -m pm_agent.bot_platforms feishu \
  --wiki demo/wiki --workspace demo --feishu demo/exports/feishu.json \
  --config private/bot_routes.json --ledger private/feishu-receipts.sqlite
```

参考：[事件订阅 Python SDK](https://open.feishu.cn/document/server-side-sdk/python--sdk/handle-events)、[机器人消息交互教程](https://open.feishu.cn/document/home/interactive-session-based-robot/introduction)。

## 2. 钉钉开放平台

1. 在 [钉钉开发者后台](https://open-dev.dingtalk.com/) 创建企业内部应用，添加机器人能力，将机器人接收消息配置为 Stream 模式，发布一个受限测试版本。
2. 为单聊/@机器人开通最小访问范围。由应用管理员从官方调试信息确认 chatbotCorpId、conversationId、senderStaffId，填入私有配置。群聊还必须明确添加 kind=group 路由，且所有群员都拥有资料访问权；默认拒绝外部组织与未批准群。
3. 将 Client ID / Client Secret 注入环境变量，运行以下命令。在允许的测试单聊或群中 @机器人并发送 `/help`。

```bash
python -m pip install '.[dingtalk-bot]'
# 通过部署环境 secret store 注入 DINGTALK_CLIENT_ID、DINGTALK_CLIENT_SECRET
python -m pm_agent.bot_platforms dingtalk \
  --wiki demo/wiki --workspace demo --dingtalk demo/exports/dingtalk.json \
  --config private/bot_routes.json --ledger private/dingtalk-receipts.sqlite
```

参考：[官方 Stream Python SDK](https://github.com/open-dingtalk/dingtalk-stream-sdk-python)、[Stream 消息协议](https://opensource.dingtalk.com/developerpedia/docs/learn/stream/protocol/)、[消息字段示例](https://opensource.dingtalk.com/developerpedia/docs/learn/bot/message/)。

## 3. 路由配置与真实工作流

复制 `demo/bot_routes.example.json` 为 `private/bot_routes.json` 并用管理员核验的真实 **路由** 替换虚构 ID。不是对话内自助授权：每条必须精确匹配平台/组织/会话/用户/会话类型；不支持通配符。一个进程只加载一个 workspace 的已批准资料；应用管理员必须保证所有允许接收者有相同的文档访问范围。这不是完整的单文档 ACL 或企业 SSO，不要将私密文件混入共享群知识库。

示例（首轮验证请使用合成资料）：

- `/ask 提审时审批数据权限如何定义`：证据摘录及版本行号，证据不足即明确拒绝推断。
- `/review 采购审批列表要新增筛选和超时提醒`：给出待确认问题和风险。
- `/prd 采购审批列表需要状态筛选`、`/ui 采购审批列表需要状态筛选`、`/accept 采购审批列表需要状态筛选`：PRD草案、UI建议、验收用例。
- `/ops {…}`：使用 demo/ops_* 的结构化 JSON 检查 RICE、指标埋点、版本影响、决策冲突。不能凭自然语句自动填写未给出的数据。

## 4. 安全与验收

- 合成数据及私有 allowlist 默认拒绝；群聊必须明确 @ 自身机器人。仅回复收到的原会话，不主动群发、不创建或修改公司文档、审批或任务；所有决策由人签核。没有真实凭据或事件时不会调用外部平台。
- 接收回调只排队，单个 worker 处理，队列上限32。持久化 SQLite 去重只存消息哈希，不记录原文、ID或凭据。预留回执后若进程在发送前崩溃，答复可能丢失；不自动重放以免泄露/重复消息，以新消息重新请求。定期轮转回执文件需按企业留存要求处理。
- 钉钉仅把回复发到已认证 Stream 事件提供的官方 `oapi.dingtalk.com/robot/sendBySession`、有效期内的 HTTPS URL，拒绝跳转和其他域名；飞书由 SDK 向原 message_id 回复。
- 真实应用需要企业管理员的授权、测试账号的访问配置、后台持续运行和 API 联调。当前默认离线规则方案与模型插件接口不变；没有声称真实租户已接通、大模型推理上线或上线收益。
- 可离线运行 `python -m unittest discover -s tests -v`；装两个 SDK 后同一套测试会检查真实 SDK 对象解析、事件注册和请求构造（传输仍使用 mock）。上线门禁：验证授权单聊/群 @、非授权用户拒绝、外部组织拒绝、重复事件不重复答复、缺失知识证据、重启恢复和错误响应。先在合成资料测试环境走通，由管理员签核后再加载实际内部资料。
