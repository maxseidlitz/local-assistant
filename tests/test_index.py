"""Tests für den Embedding-Index: Neustart, gelöschte Notizen, Watcher."""

from __future__ import annotations

import asyncio

import pytest

import daemon.memory.index as index_module
from daemon.config import VaultConfig
from daemon.memory.index import VaultIndex
from daemon.memory.vault import Vault


class FakeEmbedder:
    async def embed(self, text: str) -> list[float]:
        return [float(len(text) % 7), 1.0, float(text.count("e"))]


QUERY = [1.0, 1.0, 1.0]


@pytest.fixture
def vault(tmp_path) -> Vault:
    return Vault(VaultConfig(path=str(tmp_path)))


def _paths(index: VaultIndex) -> set[str]:
    return {row["path"] for row in index.vector_search(QUERY)}


@pytest.mark.asyncio
async def test_vector_search_works_after_restart(vault):
    (vault.root / "a.md").write_text("Das Treffen ist am Freitag", encoding="utf-8")
    first = VaultIndex(vault, FakeEmbedder())  # type: ignore[arg-type]
    await first.index_all()
    first.close()

    second = VaultIndex(vault, FakeEmbedder())  # type: ignore[arg-type]
    assert await second.index_all() == 0  # unverändert, nichts neu eingebettet
    assert _paths(second) == {"a.md"}
    second.close()


@pytest.mark.asyncio
async def test_deleted_and_emptied_notes_leave_the_index(vault):
    for name in ("a.md", "b.md", "c.md"):
        (vault.root / name).write_text(f"Inhalt {name}", encoding="utf-8")
    index = VaultIndex(vault, FakeEmbedder())  # type: ignore[arg-type]
    await index.index_all()

    (vault.root / "a.md").unlink()
    (vault.root / "b.md").write_text("", encoding="utf-8")
    await index.index_all()

    assert _paths(index) == {"c.md"}
    index.close()


@pytest.mark.asyncio
async def test_watcher_picks_up_new_and_deleted_notes(vault, monkeypatch):
    monkeypatch.setattr(index_module, "DEBOUNCE_SECONDS", 0.05)
    index = VaultIndex(vault, FakeEmbedder())  # type: ignore[arg-type]
    index.start_watcher(asyncio.get_running_loop())

    async def wait_for(expected: set[str]) -> None:
        for _ in range(100):
            if _paths(index) == expected:
                return
            await asyncio.sleep(0.05)
        assert _paths(index) == expected

    try:
        note = vault.root / "neu.md"
        note.write_text("Neue Notiz", encoding="utf-8")
        await wait_for({"neu.md"})
        note.unlink()
        await wait_for(set())
    finally:
        index.close()
