"""Inspect what the crosstab xlsx actually contains, and verify BRD figures."""
import openpyxl

PATH = "out/crosstab_Cohortwise_POS_T.xlsx"
wb = openpyxl.load_workbook(PATH, data_only=True)

print(f"file      : {PATH}")
print(f"sheetnames: {wb.sheetnames}\n")

for sn in wb.sheetnames:
    ws = wb[sn]
    print("=" * 78)
    print(f"SHEET '{sn}'   dims={ws.dimensions}  max_row={ws.max_row} max_col={ws.max_column}")
    print("=" * 78)
    for r_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
        cells = ["" if c is None else str(c) for c in row]
        # trim trailing blanks
        while cells and cells[-1] == "":
            cells.pop()
        if not cells:
            continue
        print(f"  r{r_idx:<3} | " + " | ".join(c[:16] for c in cells[:22]))
        if r_idx > 40:
            print("  ... (truncated)")
            break
