import argparse
import json
from pathlib import Path
from .sources import load_wiki, load_export
from .index import WikiIndex
from .workflow import PMCopilot


def build(wiki, workspace, feishu=None, dingtalk=None):
    docs = load_wiki(wiki, workspace)
    for path, provider in ((feishu, "feishu"), (dingtalk, "dingtalk")):
        if path:
            docs.extend(load_export(path, workspace, provider))
    return PMCopilot(WikiIndex(docs, workspace))


def main(argv=None):
    parser = argparse.ArgumentParser(description="PMO Business Requirements Copilot | PMO业务需求辅助助手")
    parser.add_argument("--wiki", default="demo/wiki")
    parser.add_argument("--workspace", default="demo")
    parser.add_argument("--feishu", help="Normalized read-only Feishu export JSON")
    parser.add_argument("--dingtalk", help="Normalized read-only DingTalk export JSON")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("ask"); p.add_argument("question")
    p = sub.add_parser("onboard"); p.add_argument("--focus", default="业务 产品 指标 流程 负责人 需求 数据 发布")
    p = sub.add_parser("review"); p.add_argument("demand")
    p = sub.add_parser("prd"); p.add_argument("demand")
    for field in ("requester", "actors", "outcome", "current-ui", "constraints"):
        p.add_argument("--" + field, default="")
    sub.add_parser("sources")
    p = sub.add_parser("ops"); p.add_argument("input", help="JSON product operations input")
    p = sub.add_parser("serve"); p.add_argument("--port", type=int, default=8769)
    args = parser.parse_args(argv)
    if args.command == "ops":
        from .product_ops import run_product_ops
        path = Path(args.input)
        if path.stat().st_size > 2*1024*1024:
            parser.error("input exceeds 2MB")
        print(json.dumps(run_product_ops(json.loads(path.read_text(encoding="utf-8"))),ensure_ascii=False,indent=2));return
    agent = build(args.wiki, args.workspace, args.feishu, args.dingtalk)
    if args.command == "serve":
        from .web import serve
        serve(agent, args.port)
        return
    if args.command == "ask":
        result = agent.ask(args.question)
    elif args.command == "onboard":
        result = agent.onboard(args.focus)
    elif args.command == "review":
        result = agent.review(args.demand)
    elif args.command == "prd":
        result = agent.prd(args.demand, requester=args.requester, actors=args.actors,
                           outcome=args.outcome, current_ui=args.current_ui, constraints=args.constraints)
    else:
        result = [{"id": d.source_id, "type": d.source_type, "title": d.title,
                   "locator": d.locator, "version": d.version, "sha256": d.digest}
                  for d in agent.index.documents]
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
