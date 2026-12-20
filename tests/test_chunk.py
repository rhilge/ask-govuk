from askgovuk.chunk import chunk_document, split_html

HTML = """
<p>Intro paragraph.</p>
<h2>Who must register</h2>
<p>You must register if you earn over the limit.</p>
<table><tr><th>Band</th><th>Rate</th></tr><tr><td>Basic</td><td>20%</td></tr></table>
<h2>Deadlines</h2>
<ul><li>31 October</li><li>31 January</li></ul>
"""


def test_splits_on_headings_and_keeps_tables_whole():
    sections = split_html(HTML, "Overview", min_chars=0)
    assert [h for h, _ in sections] == ["Overview", "Who must register", "Deadlines"]
    assert "Band | Rate\nBasic | 20%" in sections[1][1]
    assert "- 31 October" in sections[2][1]


def test_guide_parts_get_their_own_urls():
    doc = {
        "base_path": "/self-assessment-tax-returns",
        "title": "Self Assessment tax returns",
        "public_updated_at": "2024-11-05T16:46:12+00:00",
        "details": {"parts": [{"slug": "deadlines", "title": "Deadlines", "body": HTML}]},
    }
    chunks = chunk_document(doc)
    assert chunks[0].url == "https://www.gov.uk/self-assessment-tax-returns/deadlines"
    assert chunks[0].id == "/self-assessment-tax-returns/deadlines#0"
    assert all(c.updated == "2024-11-05T16:46:12+00:00" for c in chunks)


def test_short_sections_are_merged_up_to_the_size_limit():
    sections = split_html(HTML, "Overview")
    assert len(sections) == 1
    assert "Who must register\nYou must register" in sections[0][1]
    assert "Deadlines\n- 31 October" in sections[0][1]
