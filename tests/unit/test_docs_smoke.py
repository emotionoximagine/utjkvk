# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCS_DIR = REPO_ROOT / "docs"

TRUSTED_DOC_EXAMPLES: dict[str, Path] = {
    "temporary-handler": DOCS_DIR / "receiving.md",
}

_MARKER_RE = re.compile(r"^<!--\s*aiowapy:smoke-example\s+([a-z0-9-]+)\s*-->$")

_LIFECYCLE_RUNNER = """
import asyncio
import sys
from pathlib import Path

from aiowapy import Client, MessageEvent

source = sys.stdin.read()
marker = "# ... later"
register_lines: list[str] = []
remove_lines: list[str] = []
seen_marker = False
for line in source.splitlines():
    if not seen_marker and line.strip().startswith(marker):
        seen_marker = True
        continue
    if seen_marker:
        remove_lines.append(line)
    else:
        register_lines.append(line)

if not seen_marker or not register_lines or not remove_lines:
    raise AssertionError("Expected register and remove sections separated by '# ... later'")

register_source = "\\n".join(register_lines) + "\\n"
remove_source = "\\n".join(remove_lines) + "\\n"
session_path = Path(sys.argv[1])


async def main() -> None:
    full_client = Client(session_path)
    full_ns = {"Client": Client, "MessageEvent": MessageEvent, "client": full_client}
    exec(compile(source, "<docs-full>", "exec"), full_ns, full_ns)

    client = Client(session_path)
    ns = {"Client": Client, "MessageEvent": MessageEvent, "client": client}
    exec(compile(register_source, "<docs-register>", "exec"), ns, ns)

    first = MessageEvent(
        chat_jid="49123456789@s.whatsapp.net",
        sender_jid="49123456789@s.whatsapp.net",
        message_id="doc-smoke-1",
        text="hello-temporary",
    )
    assert await client.router.dispatch(first) == 1

    exec(compile(remove_source, "<docs-remove>", "exec"), ns, ns)

    second = MessageEvent(
        chat_jid="49123456789@s.whatsapp.net",
        sender_jid="49123456789@s.whatsapp.net",
        message_id="doc-smoke-2",
        text="after-removal",
    )
    assert await client.router.dispatch(second) == 0

    # Confirm calling removal again stays harmless.
    exec(compile(remove_source, "<docs-remove-twice>", "exec"), ns, ns)
    assert await client.router.dispatch(second) == 0


asyncio.run(main())
"""


def extract_opted_in_example(markdown: str, example_id: str) -> str:
    """Return a single explicitly opted-in Python block from trusted Markdown."""
    if example_id not in TRUSTED_DOC_EXAMPLES:
        raise ValueError(f"Example {example_id!r} is not in TRUSTED_DOC_EXAMPLES")

    lines = markdown.splitlines()
    matches: list[str] = []
    idx = 0
    while idx < len(lines):
        m = _MARKER_RE.match(lines[idx].strip())
        if not m or m.group(1) != example_id:
            idx += 1
            continue
        cursor = idx + 1
        while cursor < len(lines) and not lines[cursor].strip():
            cursor += 1
        if cursor >= len(lines) or lines[cursor].strip() != "```python":
            raise ValueError(
                f"Opt-in marker {example_id!r} must be followed by a ```python code block"
            )
        cursor += 1
        block: list[str] = []
        while cursor < len(lines) and lines[cursor].strip() != "```":
            block.append(lines[cursor])
            cursor += 1
        if cursor >= len(lines):
            raise ValueError(f"Unclosed ```python fence for example {example_id!r}")
        matches.append("\n".join(block) + "\n")
        idx = cursor + 1

    if len(matches) != 1:
        raise ValueError(
            f"Expected exactly 1 opted-in block for {example_id!r}, found {len(matches)}"
        )
    return matches[0]


def _run_temporary_handler_smoke(
    source: str,
    tmp_path: Path,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", _LIFECYCLE_RUNNER, str(tmp_path / "doc-smoke.session")],
        input=source,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_receiving_temporary_handler_example_runs_offline_lifecycle(tmp_path: Path) -> None:
    doc_path = TRUSTED_DOC_EXAMPLES["temporary-handler"]
    source = extract_opted_in_example(doc_path.read_text(encoding="utf-8"), "temporary-handler")

    result = _run_temporary_handler_smoke(source, tmp_path)

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ["hello-temporary"]
    assert not (tmp_path / "doc-smoke.session").exists()


def test_broken_call_signature_fails_doc_smoke_check(tmp_path: Path) -> None:
    doc_path = TRUSTED_DOC_EXAMPLES["temporary-handler"]
    source = extract_opted_in_example(doc_path.read_text(encoding="utf-8"), "temporary-handler")
    broken = source.replace(
        "client.router.remove(temporary)",
        "client.router.remove(MessageEvent, temporary)",
    )
    assert broken != source

    result = _run_temporary_handler_smoke(broken, tmp_path)

    assert result.returncode != 0
    assert "TypeError" in result.stderr


def test_extractor_ignores_unmarked_blocks_and_untrusted_ids() -> None:
    sample = (
        "# Untrusted\n\n"
        "```python\n"
        "raise SystemExit('unmarked block must never be selected')\n"
        "```\n\n"
        "<!-- aiowapy:smoke-example untrusted -->\n\n"
        "```python\n"
        "print('unlisted')\n"
        "```\n\n"
        "<!-- aiowapy:smoke-example temporary-handler -->\n\n"
        "```python\n"
        "x = 1\n"
        "```\n"
    )
    with pytest.raises(ValueError, match="TRUSTED_DOC_EXAMPLES"):
        extract_opted_in_example(sample, "untrusted")

    extracted = extract_opted_in_example(sample, "temporary-handler")
    assert extracted == "x = 1\n"
