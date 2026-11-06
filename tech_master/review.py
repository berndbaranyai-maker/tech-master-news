"""Local approval receipt binding an explicit decision to exact text and media.

This module never sends a post. The chat/Metricool connector performs publishing
only after the user approves the concrete preview. Approval is invalid on edits.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def fingerprint(path: Path) -> str:
    post = json.loads(path.read_text(encoding="utf-8"))
    content = {k: v for k, v in post.items() if k not in {"status", "approval", "publication"}}
    digest = hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode())
    for name in post.get("media", []):
        media = (path.parent / name).resolve()
        if not media.is_relative_to(path.parent.resolve()):
            raise ValueError("Media must remain inside the post directory")
        digest.update(media.read_bytes())
    return digest.hexdigest()


def decide(path: Path, decision: str, actor: str) -> dict:
    post = json.loads(path.read_text(encoding="utf-8"))
    if post.get("publication"):
        raise ValueError("Already submitted; create a new post for changes")
    if not actor.strip():
        raise ValueError("A named reviewer is required")
    if decision not in {"APPROVED", "REJECTED"}:
        raise ValueError("Explicit approval or rejection required")
    if decision == "APPROVED" and (
        not post.get("sources_checked") or not post.get("media")
        or not post.get("caption", "").strip()
    ):
        raise ValueError("Checked sources, caption and finished media required")
    post["status"] = decision
    post["approval"] = {"actor": actor.strip(), "decision": decision,
                        "at": datetime.now(timezone.utc).isoformat(),
                        "fingerprint": fingerprint(path)}
    path.write_text(json.dumps(post, ensure_ascii=False, indent=2), encoding="utf-8")
    return post


def assert_publishable(path: Path) -> dict:
    post = json.loads(path.read_text(encoding="utf-8"))
    approval = post.get("approval", {})
    if post.get("status") != "APPROVED" or approval.get("decision") != "APPROVED":
        raise ValueError("Manual approval missing")
    if post.get("publication"):
        raise ValueError("Already submitted; do not retry blindly")
    if approval.get("fingerprint") != fingerprint(path):
        raise ValueError("Content changed after approval; ask again")
    return post


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("post", type=Path)
    parser.add_argument("action", choices=["approve", "reject", "check"])
    parser.add_argument("--reviewer", default="")
    args = parser.parse_args()
    if args.action == "check":
        assert_publishable(args.post)
        print("Approval valid. Nothing has been published.")
    else:
        decide(args.post, "APPROVED" if args.action == "approve" else "REJECTED", args.reviewer)
        print("Decision recorded. Nothing has been published.")
