"""Git metadata helpers used by source snapshot generators."""

from pathlib import Path


def git_commit_hash(source_dir: Path) -> str:
    """Resolve HEAD by reading loose refs, packed refs, or a detached hash."""
    git_dir = source_dir / ".git"
    head_content = (git_dir / "HEAD").read_text(encoding="utf-8").strip()

    if not head_content.startswith("ref:"):
        return head_content

    ref_path = head_content.removeprefix("ref:").strip()
    loose_ref_file = git_dir / ref_path
    if loose_ref_file.exists():
        return loose_ref_file.read_text(encoding="utf-8").strip()

    packed_refs = (git_dir / "packed-refs").read_text(encoding="utf-8")
    for line in packed_refs.splitlines():
        if line.startswith("#") or " " not in line:
            continue
        commit_hash, packed_ref_path = line.split(" ", 1)
        if packed_ref_path == ref_path:
            return commit_hash
    raise ValueError(f"Could not resolve ref {ref_path!r} in {git_dir} (checked loose ref and packed-refs)")
