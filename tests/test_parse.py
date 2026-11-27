from app import parse


def test_pairs_doi_apa_ieee():
    text = "\n".join([
        "Coral bleaching has become more frequent [Hughes et al., 2017, 10.1038/nature21707]",
        'Feedback improves maths [Okafor, N., & Lindqvist, S. (2021). Formative feedback in classrooms. Demo J., 1, 1-2.]',
        'Sleep affects memory. [A. Rivera and B. Chen, "Short sleep and recall in teens," Demo J., 2019]',
        "A line with no reference at all",
    ])
    pairs, warnings = parse.parse_pairs(text)
    cits = parse.finalize(pairs)
    assert [c.id for c in cits] == ["c1", "c2", "c3"]
    assert cits[0].doi == "10.1038/nature21707" and cits[0].year == 2017 and cits[0].authors == ["Hughes"]
    assert cits[0].sentence == "Coral bleaching has become more frequent"
    assert cits[1].year == 2021 and cits[1].title == "Formative feedback in classrooms" and cits[1].authors[0] == "Okafor"
    assert cits[2].title == "Short sleep and recall in teens" and cits[2].authors[0] == "Rivera"
    assert "1 line had no reference and was skipped" in warnings[0]


def test_essay_author_year_with_references_header():
    text = ("Sleep matters (Smith & Lee, 2019). Exercise helps (Jones et al., 2020; Smith & Lee, 2019).\n\n"
            "References\nSmith, A., & Lee, B. (2019). Sleep and mind. J. Test, 1, 1-9. https://doi.org/10.1234/abc.\n"
            "Jones, C., Park, D., & Kim, E. (2020). Exercise and mood. J. Test, 2, 2-9.")
    pairs, warnings, unlinked = parse.parse_essay(text)
    cits = parse.finalize(pairs)
    assert unlinked == 0 and len(cits) == 3
    assert cits[0].sentence == "Sleep matters." and cits[0].doi == "10.1234/abc" and cits[0].year == 2019
    assert cits[1].sentence == "Exercise helps." and cits[1].authors[0] == "Jones" and cits[1].year == 2020
    assert cits[2].doi == "10.1234/abc"


def test_essay_numeric_cites_and_ranges():
    text = ("Alpha is true [1]. Beta and gamma are true [2, 3]. Delta [1-2].\n\nReferences\n"
            "[1] A. Smith, \"First paper title here,\" J. T., 2018.\n[2] B. Jones, \"Second paper title here,\" J. T., 2019.\n"
            "[3] C. Lee, \"Third paper title here,\" J. T., 2020.")
    pairs, w, unlinked = parse.parse_essay(text)
    cits = parse.finalize(pairs)
    assert unlinked == 0
    assert [c.year for c in cits] == [2018, 2019, 2020, 2018, 2019]
    assert cits[0].title == "First paper title here" and cits[0].sentence == "Alpha is true."


def test_unlinked_cite_is_counted_with_warning():
    text = "Claim one (Nobody, 1999).\n\nReferences\nSmith, A. (2019). Something else entirely. J. T."
    pairs, warnings, unlinked = parse.parse_essay(text)
    assert pairs == [] and unlinked == 1 and "could not be linked" in warnings[0]


def test_zero_citations_and_auto_mode():
    assert parse.regex_parse("Just some plain text without any references.", "auto")[0] == []
    pairs, _, _ = parse.regex_parse("X is so. [Smith, 2019]", "auto")
    assert pairs == [("X is so.", "Smith, 2019")]


def test_dedupe_and_non_ascii_authors():
    text = "Claim. [Müller, K., & Zhāng, W. (2020). A title about things. J.]\nClaim. [Müller, K., & Zhāng, W. (2020). A title about things. J.]"
    cits = parse.finalize(parse.parse_pairs(text)[0])
    assert len(cits) == 1 and cits[0].authors[0] == "Müller"


async def test_parse_without_llm_returns_empty_not_error(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    res = await parse.parse("nothing citeable in this text at all")
    assert res.citations == []
