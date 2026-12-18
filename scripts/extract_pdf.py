"""Extract text (and tables) from the business requirements PDF."""
import sys
import pymupdf

PDF = "docs/Cohort-Wise-Bounce-Business-Requirements.pdf"

doc = pymupdf.open(PDF)
print(f"### PAGES: {doc.page_count}")
print(f"### METADATA: {doc.metadata}")

out = []
for i, page in enumerate(doc):
    out.append(f"\n{'='*70}\n=== PAGE {i+1} / {doc.page_count} ===\n{'='*70}")
    text = page.get_text("text")
    out.append(text.rstrip())

    # tables
    try:
        tf = page.find_tables()
        for t_idx, tbl in enumerate(tf.tables):
            out.append(f"\n--- [page {i+1}] TABLE {t_idx+1} ---")
            for row in tbl.extract():
                cells = ["" if c is None else str(c).replace("\n", " ").strip() for c in row]
                out.append(" | ".join(cells))
    except Exception as e:  # pragma: no cover
        out.append(f"[table extraction failed: {e}]")

    # images present on page (diagrams/screenshots won't have text)
    imgs = page.get_images(full=True)
    if imgs:
        out.append(f"\n[page {i+1} contains {len(imgs)} embedded image(s)]")

text_all = "\n".join(out)
with open("docs/requirements_extracted.txt", "w") as fh:
    fh.write(text_all)

print(text_all)
