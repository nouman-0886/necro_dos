"""Virtual Filesystem (VFS) for NECRO-DOS with corruption, tampering, and cloaking."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
from typing import Dict, List, Optional, Tuple


@dataclass
class VFSNode:
    """Represents a file or directory inside NECRO-DOS."""

    name: str
    is_dir: bool = False
    content: str = ""
    raw_bytes: Optional[bytes] = None
    hidden: bool = False
    locked: bool = False
    lock_reason: str = ""
    corrupted: bool = False
    quarantined: bool = False
    cloaked: bool = False
    infected: bool = False
    read_only: bool = False
    expected_sha: Optional[str] = None
    read_count: int = 0
    mutated_content: Optional[str] = None
    children: Dict[str, "VFSNode"] = field(default_factory=dict)

    def current_sha(self) -> str:
        """Return short 8-char integrity digest of file contents."""
        data = self.raw_bytes if self.raw_bytes is not None else self.content.encode("utf-8", errors="replace")
        return hashlib.sha256(data).hexdigest()[:12]

    def is_tampered(self) -> bool:
        """Return True if the file has an expected hash that no longer matches."""
        if not self.expected_sha or self.is_dir:
            return False
        return self.current_sha() != self.expected_sha

    def bytes_data(self) -> bytes:
        """Return binary representation for hex/strings inspection."""
        if self.raw_bytes is not None:
            return self.raw_bytes
        return self.content.encode("utf-8", errors="replace")


class VirtualFileSystem:
    """Hierarchical in-memory filesystem supporting POSIX-style paths and haunting mutations."""

    def __init__(self) -> None:
        self.root = VFSNode(name="", is_dir=True)
        self.cwd: str = "/home/operator"
        self.quarantine_dir = VFSNode(name="quarantine", is_dir=True, hidden=True)

    @staticmethod
    def normalize_path(path: str, cwd: str = "/") -> str:
        """Resolve relative paths, '.', and '..' into a canonical absolute POSIX path."""
        if not path:
            return cwd or "/"
        # Support playful DOS-style backslashes or C:\ prefixes gracefully
        cleaned = path.strip().replace("\\", "/")
        if cleaned.lower().startswith("c:"):
            cleaned = cleaned[2:] or "/"
        if cleaned.startswith("~"):
            cleaned = "/home/operator" + cleaned[1:]

        if cleaned.startswith("/"):
            parts = cleaned.split("/")
        else:
            parts = cwd.split("/") + cleaned.split("/")

        resolved: List[str] = []
        for part in parts:
            if not part or part == ".":
                continue
            if part == "..":
                if resolved:
                    resolved.pop()
            else:
                resolved.append(part)
        return "/" + "/".join(resolved)

    def resolve(self, path: str) -> Tuple[Optional[VFSNode], str]:
        """Return (node, canonical_path) or (None, canonical_path) if missing."""
        canon = self.normalize_path(path, self.cwd)
        if canon == "/":
            return self.root, "/"
        parts = [p for p in canon.split("/") if p]
        curr = self.root
        for part in parts:
            if not curr.is_dir or part not in curr.children:
                return None, canon
            curr = curr.children[part]
        return curr, canon

    def _ensure_dir(self, dir_path: str, hidden: bool = False, locked: bool = False, lock_reason: str = "") -> VFSNode:
        """Create directory hierarchy if absent and return the leaf directory node."""
        canon = self.normalize_path(dir_path, "/")
        if canon == "/":
            return self.root
        parts = [p for p in canon.split("/") if p]
        curr = self.root
        for idx, part in enumerate(parts):
            if part not in curr.children:
                is_leaf = idx == len(parts) - 1
                curr.children[part] = VFSNode(
                    name=part,
                    is_dir=True,
                    hidden=hidden if is_leaf else False,
                    locked=locked if is_leaf else False,
                    lock_reason=lock_reason if is_leaf else "",
                )
            curr = curr.children[part]
        return curr

    def add_dir(self, path: str, **kwargs) -> VFSNode:
        """Explicitly register a directory with optional attributes."""
        return self._ensure_dir(path, **kwargs)

    def add_file(
        self,
        path: str,
        content: str = "",
        raw_bytes: Optional[bytes] = None,
        hidden: bool = False,
        locked: bool = False,
        lock_reason: str = "",
        corrupted: bool = False,
        infected: bool = False,
        read_only: bool = False,
        expected_sha: Optional[str] = None,
        mutated_content: Optional[str] = None,
    ) -> VFSNode:
        """Create or overwrite a file at the given absolute path."""
        canon = self.normalize_path(path, "/")
        parent_path, _, filename = canon.rpartition("/")
        parent = self._ensure_dir(parent_path or "/")
        node = VFSNode(
            name=filename,
            is_dir=False,
            content=content,
            raw_bytes=raw_bytes,
            hidden=hidden or filename.startswith("."),
            locked=locked,
            lock_reason=lock_reason,
            corrupted=corrupted,
            infected=infected,
            read_only=read_only,
            expected_sha=expected_sha,
            mutated_content=mutated_content,
        )
        parent.children[filename] = node
        return node

    def remove_node(self, path: str) -> Optional[VFSNode]:
        """Remove and return a node from its parent directory."""
        canon = self.normalize_path(path, self.cwd)
        if canon == "/":
            return None
        parent_path, _, name = canon.rpartition("/")
        parent, _ = self.resolve(parent_path or "/")
        if parent and parent.is_dir and name in parent.children:
            return parent.children.pop(name)
        return None

    def move_node(self, src_path: str, dst_path: str) -> bool:
        """Move or rename a node within the VFS."""
        src_canon = self.normalize_path(src_path, self.cwd)
        dst_canon = self.normalize_path(dst_path, self.cwd)
        if src_canon == "/" or src_canon == dst_canon:
            return False
        node, _ = self.resolve(src_canon)
        if not node:
            return False
        dst_parent_path, _, dst_name = dst_canon.rpartition("/")
        dst_parent, _ = self.resolve(dst_parent_path or "/")
        if not dst_parent or not dst_parent.is_dir:
            return False
        self.remove_node(src_canon)
        node.name = dst_name
        dst_parent.children[dst_name] = node
        return True

    def list_dir(self, path: Optional[str] = None, show_hidden: bool = False) -> Tuple[Optional[List[VFSNode]], str]:
        """List directory contents respecting hidden and cloaked flags."""
        target = self.cwd if path is None else path
        node, canon = self.resolve(target)
        if not node or not node.is_dir:
            return None, canon
        if node.locked:
            return [], canon
        entries = []
        for child in sorted(node.children.values(), key=lambda n: (not n.is_dir, n.name.lower())):
            if child.cloaked:
                continue
            if child.hidden and not show_hidden:
                continue
            entries.append(child)
        return entries, canon

    def all_files(self, prefix: str = "/") -> List[Tuple[str, VFSNode]]:
        """Walk the entire filesystem returning (canonical_path, node) for all files."""
        results: List[Tuple[str, VFSNode]] = []

        def _walk(node: VFSNode, cur_path: str) -> None:
            for name, child in sorted(node.children.items()):
                child_path = f"{cur_path.rstrip('/')}/{name}"
                if child.is_dir:
                    _walk(child, child_path)
                else:
                    results.append((child_path, child))

        start_node, start_canon = self.resolve(prefix)
        if start_node and start_node.is_dir:
            _walk(start_node, start_canon)
        return results

    def complete_path(self, partial: str) -> List[str]:
        """Return matching child paths for Tab autocompletion."""
        cleaned = partial.replace("\\", "/")
        if "/" in cleaned:
            dir_part, _, prefix = cleaned.rpartition("/")
            dir_lookup = dir_part or "/"
        else:
            dir_lookup = self.cwd
            prefix = cleaned
            dir_part = ""

        node, _ = self.resolve(dir_lookup)
        if not node or not node.is_dir or node.locked:
            return []

        matches = []
        for name, child in sorted(node.children.items()):
            if child.cloaked:
                continue
            if child.hidden and not prefix.startswith("."):
                continue
            if name.startswith(prefix):
                suffix = "/" if child.is_dir else ""
                if "/" in cleaned:
                    base = dir_part.rstrip("/") + "/"
                    matches.append(f"{base}{name}{suffix}")
                else:
                    matches.append(f"{name}{suffix}")
        return matches
