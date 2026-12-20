import pytest

from app.chunking import chunk_document


def test_chunking_splits_long_document():
    text = " ".join(f"word{i}" for i in range(300))
    chunks = chunk_document("doc.md", text, chunk_size=120, overlap=30)
    assert len(chunks) >= 3
    assert all(len(c.text.split()) <= 120 for c in chunks)


def test_chunking_metadata_and_ids():
    chunks = chunk_document("leave-policy.md", "hello world " * 80,
                            title="Leave Policy", chunk_size=50, overlap=10)
    assert chunks[0].chunk_id == "leave-policy.md#0"
    assert chunks[1].chunk_id == "leave-policy.md#1"
    assert chunks[0].source == "leave-policy.md"
    assert chunks[0].title == "Leave Policy"
    assert chunks[1].chunk_index == 1


def test_chunking_overlap_shares_words():
    text = " ".join(f"w{i}" for i in range(100))
    chunks = chunk_document("d.md", text, chunk_size=40, overlap=10)
    first = set(chunks[0].text.split())
    second = set(chunks[1].text.split())
    assert len(first & second) == 10  # exactly the overlap window


def test_chunking_short_and_empty():
    assert len(chunk_document("d.md", "only a few words")) == 1
    assert chunk_document("d.md", "   ") == []


def test_chunking_rejects_bad_overlap():
    with pytest.raises(ValueError):
        chunk_document("d.md", "some text here", chunk_size=10, overlap=10)


def test_chunking_preserves_markdown_headings():
    text = "# Title\n\n## Sick Leave\nEmployees get sick leave every year."
    chunks = chunk_document("d.md", text)
    assert "## Sick Leave" in chunks[0].text
