"""Read-only adapters. Workspace IDs scope all inputs; no remote or write APIs."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import re


@dataclass(frozen=True)
class Document:
    workspace: str
    source_id: str
    source_type: str
    title: str
    text: str
    locator: str
    version: str

    @property
    def digest(self):
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()


def _workspace(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", value):
        raise ValueError("workspace must be 1-64 ASCII letters, digits, - or _")
    return value


def load_wiki(root, workspace):
    """A user chooses the root. Symbolic links are never followed."""
    workspace = _workspace(workspace)
    root = Path(root)
    if not root.is_dir() or root.is_symlink():
        raise ValueError("wiki root must be an existing, non-symlink directory")
    root = root.resolve()
    docs = []
    for path in sorted(root.rglob("*.md")):
        if path.is_symlink() or any(p.is_symlink() for p in path.parents if p != root):
            continue
        rel = path.relative_to(root)
        if any(part.startswith(".") for part in rel.parts):
            continue
        if not path.resolve().is_relative_to(root) or path.stat().st_size > 512 * 1024:
            continue
        body = path.read_text(encoding="utf-8")
        title = next((line.lstrip("# ").strip() for line in body.splitlines()
                      if line.startswith("# ") and line.strip("# ")), rel.stem)
        docs.append(Document(workspace, f"wiki:{rel.as_posix()}", "wiki", title,
                             body, rel.as_posix(), "local"))
    return docs


def load_export(path, workspace, provider):
    """Read an explicitly selected *normalized fixture/export*, not a live API.
    The format is our adapter contract, not a vendor's proprietary response.
    """
    workspace = _workspace(workspace)
    if provider not in {"feishu", "dingtalk"}:
        raise ValueError("unsupported provider")
    path = Path(path)
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 2 * 1024 * 1024:
        raise ValueError("invalid export file")
    obj = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(obj, dict) or obj.get("workspace") != workspace or obj.get("provider") != provider:
        raise ValueError("export workspace/provider mismatch")
    docs = []
    for rec in obj.get("documents", []):
        required = ("id", "title", "text", "locator", "version")
        if not isinstance(rec, dict) or any(not isinstance(rec.get(k), str) or not rec[k].strip() for k in required):
            raise ValueError("incomplete export record")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", rec["id"]):
            raise ValueError("invalid source identifier")
        if not rec["locator"].startswith(f"{provider}://"):
            raise ValueError("locator must use a normalized provider URI")
        docs.append(Document(workspace, f"{provider}:{rec['id']}", provider, rec["title"],
                             rec["text"], rec["locator"], rec["version"]))
    return docs
