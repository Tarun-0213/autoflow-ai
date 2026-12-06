"""Tests for Module 2: ResumeParsingAgent (PDF and DOCX extraction)."""

import docx
import pymupdf

from app.agents.resume_parser import ResumeParsingAgent


def test_parse_pdf_resume(tmp_path):
    pdf_path = tmp_path / "sample.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    lines = [
        "Ananya Rao",
        "ananya.rao@example.com | +91 9000112233",
        "Skills",
        "Python, FastAPI, PostgreSQL, Machine Learning, Scikit-learn",
        "Experience",
        "ML Intern at DataWave (2024 - 2026) - 2 years of experience",
        "Education",
        "B.Tech Computer Science, 2025",
    ]
    for i, line in enumerate(lines):
        page.insert_text((50, 50 + i * 18), line, fontsize=11)
    doc.save(str(pdf_path))
    doc.close()

    parser = ResumeParsingAgent()
    result = parser.parse_resume(pdf_path)

    assert result["full_name"] == "Ananya Rao"
    assert result["email"] == "ananya.rao@example.com"
    assert "Python" in result["skills"] or "python" in [s.lower() for s in result["skills"]]
    assert result["experience_years"] >= 2.0
    assert result["education"]


def test_parse_docx_resume_and_missing_fields(tmp_path):
    docx_path = tmp_path / "incomplete.docx"
    document = docx.Document()
    document.add_paragraph("Kabir Singh")
    document.add_paragraph("Skills")
    document.add_paragraph("Python, Git")
    document.save(str(docx_path))

    parser = ResumeParsingAgent()
    result = parser.parse_resume(docx_path)

    assert result["full_name"] == "Kabir Singh"
    assert "email" in result["missing_fields"]
    assert "phone" in result["missing_fields"]
