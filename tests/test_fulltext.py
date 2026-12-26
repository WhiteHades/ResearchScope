"""Tests for src/fulltext/segmenter.py and src/fulltext/pdf_resolver.py.

No network or GROBID required: segment() is fed small TEI samples and
resolve_pdf_url() is a pure function of the paper dict.
"""

import pytest

from src.fulltext.pdf_resolver import resolve_pdf_url
from src.fulltext.segmenter import _classify, _norm_head, segment

TEI_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0">
  <teiHeader>
    <profileDesc>
      <abstract><p>Abstract text.</p></abstract>
    </profileDesc>
  </teiHeader>
  <text>
    <body>
      <div><head>1 Introduction</head><p>Intro para.</p></div>
      <div>
        <head>2 <hi>Method</hi></head>
        <p>Method <ref type="bibr">[1]</ref> details.</p>
        <p>Second para.</p>
      </div>
      <div><head>Acknowledgements</head><p>Thanks to everyone.</p></div>
      <div><p>No head, should be dropped.</p></div>
      <div><head>3 Experimental Results</head><p>Experiment para.</p></div>
      <div><head>4 Results</head><p>First result.</p></div>
      <div><head>5 Ablation Study</head><p>Second result.</p></div>
      <div><head>6 Conclusion</head></div>
    </body>
  </text>
</TEI>
"""


# ---------------------------------------------------------------- segmenter


@pytest.mark.parametrize(
    ("head", "expected"),
    [
        ("1 Introduction", "introduction"),
        ("1. Introduction", "introduction"),
        ("3.2 Proposed Method", "proposed method"),
        ("IV. Related Work", "related work"),
        ("  RELATED WORK  ", "related work"),
        ("Conclusion:", "conclusion"),
    ],
)
def test_norm_head(head, expected):
    assert _norm_head(head) == expected


@pytest.mark.parametrize(
    ("head", "expected"),
    [
        ("1 Introduction", "introduction"),
        ("IV. Related Work", "related_work"),
        ("Literature Review", "related_work"),
        ("3.2 Proposed Method", "method"),
        ("Model Architecture", "method"),
        ("Experimental Setup", "experiments"),
        ("Implementation Details", "experiments"),
        ("Ablation Study", "results"),
        ("Discussion", "results"),
        ("Future Work", "conclusion"),
        ("Limitations", "conclusion"),
        ("Acknowledgements", None),
        ("References", None),
    ],
)
def test_classify(head, expected):
    assert _classify(head) == expected


def test_classify_experiments_wins_over_results():
    # _RULES checks experiments before results, so a combined heading
    # is bucketed as experiments. Pin that behaviour.
    assert _classify("3.2 Experimental Results") == "experiments"


def test_segment_tei_sample():
    sections = segment(TEI_SAMPLE)
    assert sections["abstract"] == "Abstract text."
    assert sections["introduction"] == "Intro para."
    assert sections["method"] == "Method [1] details. Second para."
    assert sections["experiments"] == "Experiment para."
    # Two divs classified as results are joined with a blank line.
    assert sections["results"] == "First result.\n\nSecond result."
    # Unknown-heading and no-head divs are dropped, and a classified
    # div with no paragraphs is omitted rather than left empty.
    assert "conclusion" not in sections
    assert "Thanks" not in " ".join(sections.values())
    assert "dropped" not in " ".join(sections.values())


@pytest.mark.parametrize("xml", ["", "not xml", "<TEI><unclosed", "<html></html>"])
def test_segment_invalid_or_empty_xml(xml):
    assert segment(xml) == {}


# ------------------------------------------------------------- pdf_resolver


@pytest.mark.parametrize(
    ("paper", "expected"),
    [
        # OpenReview: id encoded in the paper id, or in the forum URL.
        (
            {"source": "openreview", "id": "openreview:AbC123"},
            "https://openreview.net/pdf?id=AbC123",
        ),
        (
            {
                "source": "openreview",
                "paper_url": "https://openreview.net/forum?id=XyZ789",
            },
            "https://openreview.net/pdf?id=XyZ789",
        ),
        ({"source": "openreview"}, None),
        # ACL Anthology: id encoded in the paper id, or last URL segment.
        (
            {"source": "acl_anthology", "id": "acl:2024.acl-long.1"},
            "https://aclanthology.org/2024.acl-long.1.pdf",
        ),
        (
            {
                "source": "acl_anthology",
                "paper_url": "https://aclanthology.org/2024.acl-long.1/",
            },
            "https://aclanthology.org/2024.acl-long.1.pdf",
        ),
        ({"source": "acl_anthology"}, None),
        # CVF: /html/ page URL becomes the /papers/ PDF URL.
        (
            {
                "source": "cvf",
                "paper_url": (
                    "https://openaccess.thecvf.com/content/CVPR2024/html/"
                    "Smith_A_Paper_CVPR_2024_paper.html"
                ),
            },
            (
                "https://openaccess.thecvf.com/content/CVPR2024/papers/"
                "Smith_A_Paper_CVPR_2024_paper.pdf"
            ),
        ),
        (
            {
                "source": "cvf",
                "paper_url": "https://openaccess.thecvf.com/content/index.html",
            },
            None,
        ),
        ({"source": "cvf"}, None),
        # Sources without a derivable PDF URL, and missing fields.
        ({"source": "semantic_scholar", "id": "abc123"}, None),
        ({"source": "arxiv", "id": "2401.01234"}, None),
        ({"source": "unknown"}, None),
        ({}, None),
    ],
)
def test_resolve_pdf_url(paper, expected):
    assert resolve_pdf_url(paper) == expected
