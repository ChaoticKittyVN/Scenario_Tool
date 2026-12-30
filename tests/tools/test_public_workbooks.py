from pathlib import Path
from zipfile import ZipFile

from scripts.check_public_workbooks import findings


def test_public_demo_has_no_private_metadata():
    demo = Path(__file__).resolve().parents[2] / "agent_tools/example-demo.xlsx"
    assert not list(findings(demo))


def test_flags_user_paths_and_links_without_printing_private_values(tmp_path):
    path = tmp_path / "private.xlsx"
    with ZipFile(path, "w") as book:
        book.writestr("docProps/core.xml", "<properties><creator>PrivateName</creator></properties>")
        book.writestr("xl/workbook.xml", '<workbook><absPath url="D:\\private\\"/></workbook>')
        book.writestr("xl/externalLinks/externalLink1.xml", "<externalLink/>")
        book.writestr("xl/_rels/workbook.xml.rels",
                      '<Relationships><Relationship TargetMode="External" Target="file:///D:/private"/></Relationships>')
    result = " ".join(findings(path))
    assert all(key in result for key in ("creator", "本地路径", "外部关系", "缓存"))
    assert "PrivateName" not in result and "D:" not in result
