"""Extract text and tables from BRD v1.2."""
import pymupdf

PDF = "docs/Cohort-Wise-Bounce-Business-Requirements-v1.2.pdf"
doc = pymupdf.open(PDF)
print(f"### PAGES: {doc.page_count}")
print(f"### TITLE: {doc.metadata.get('title')}")
print(f"### CREATED: {doc.metadata.get('creationDate')}")

out = []
for i, page in enumerate(doc):
    out.append(f"\n{'=' * 70}\n=== PAGE {i + 1} / {doc.page_count} ===\n{'=' * 70}")
    out.append(page.get_text("text").rstrip())
    try:
        for t_idx, tbl in enumerate(page.find_tables().tables):
            out.append(f"\n--- [page {i + 1}] TABLE {t_idx + 1} ---")
            for row in tbl.extract():
                cells = ["" if c is None else str(c).replace("\n", " ").strip()
                         for c in row]
                out.append(" | ".join(cells))
    except Exception as e:
        out.append(f"[table extraction failed: {e}]")

text = "\n".join(out)
with open("docs/requirements_v12_extracted.txt", "w") as fh:
    fh.write(text)
print(text)
