"""Regenerates the Abu Dhabi and RAK test registers (deterministic). Dubai register is the supplied client file."""
from datetime import date, datetime, timedelta
from pathlib import Path
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

OUT = Path(__file__).parent
FUTURE = (date.today() + timedelta(days=60)).strftime("%d/%m/%Y")  # always in the future -> error row
HDR = PatternFill("solid", fgColor="D9E1F2")


def style(ws, hr, ncol):
    for c in range(1, ncol + 1):
        ws.cell(hr, c).font = Font(name="Arial", bold=True); ws.cell(hr, c).fill = HDR
        ws.column_dimensions[openpyxl.utils.get_column_letter(c)].width = 22


# ---------------- Abu Dhabi: title block, header on row 4, mixed dates, wrong due dates ----------------
def abu_dhabi():
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "AD Equipment 2026"
    ws["A1"] = "Al Noor Marine & Offshore Services - Lifting Equipment Register (Mussafah Yard, Abu Dhabi)"
    ws["A2"] = "Prepared by: HSE Dept   |   Revision 7"
    hdr = ["S.No", "Equipment Description", "Serial No.", "SWL", "Location", "Last Exam", "Next Exam Due", "Freq (months)", "Remarks"]
    for i, h in enumerate(hdr, 1): ws.cell(4, i, h)
    style(ws, 4, len(hdr))
    rows = [
        (1, "Chain pulley block 2T", "CPB-1001", "2 T", "Mussafah Yard", "14/01/2026", "14/01/2027", 12, ""),
        (2, "Lever hoist 1.5 ton", "LH-2210", "1.5 t", "Mussafah Yard", datetime(2026, 2, 3), "03/02/2027", 12, ""),
        (3, "Web sling 5m", "WS-301", "2 T", "ICAD 3 Workshop", "20-Mar-26", "20/03/2027", 12, "wrong interval in old register"),
        (4, "Round sling 10T", "RS-302", "10 t", "ICAD 3 Workshop", "20-Mar-26", "20/09/2026", 6, ""),
        (5, "Bow shackle 6.5T", "SHK-401", "6.5 ton", "Mussafah Yard", "2026.04.11", "", "", ""),
        (6, "D-shackle 3.25t", "SHK-402", "3250 kg", "Mussafah Yard", "11.04.26", "11/04/2027", 12, ""),
        (7, "Eye bolt M20", "N/A", "0.5 t", "Mussafah Yard", "05/05/2026", "", 6, "serial plate missing"),
        (8, "Man riding basket", "MRB-55", "300 kg", "Quay 4", "17/06/2026", "17/06/2027", 12, "annual"),
        (9, "MEWP boom lift 20m", "MEWP-12", "230 kg", "Quay 4", "01/07/2026", "01/01/2027", 6, ""),
        (10, "Construction hoist (passenger)", "CH-88", "1500 kg", "Khalifa Port Site", "09/07/2026", "09/01/2027", 6, ""),
        (11, "Mobile crane 80T", "MC-8001", "80 T", "Khalifa Port Site", "03/08/2026", "03/08/2027", 12, "load test due 2030?"),
        (12, "Tower crane TC-5013", "TC-501", "6 T", "Khalifa Port Site", "10/08/2026", "10/08/2027", 12, ""),
        (13, "Electric hoist 3T", "EH-77", "3 T", "Mussafah Yard", "12/02/2026", "12/02/2027", 12, ""),
        (14, "Overhead gantry crane 20T", "GC-20", "20 T", "ICAD 3 Workshop", "22/01/2026", "22/01/2027", 12, ""),
        (15, "Winch 5T", "WN-901", "5 T", "Quay 4", "14/09/2026", "14/09/2027", 12, ""),
        (16, "Forklift 5T diesel", "FK-120", "5 T", "Mussafah Yard", "03/15/2026", "", 12, "US date format?"),
        (17, "Pad eye welded plate", "PE-61", "8 t", "Quay 4", "19/05/2026", "19/05/2027", 12, ""),
        (18, "Lifting lug 12T", "PE-62", "12 t", "Quay 4", "19/05/2026", "19/11/2026", 6, ""),
        (19, "Tirfor 1.6T", "TF-14", "1600 kg", "Mussafah Yard", "07/03/2026", "07/03/2027", 12, ""),
        (20, "Hydraulic jack 20T", "HJ-20", "20 t", "ICAD 3 Workshop", "07/03/2026", "07/03/2027", 12, ""),
        (21, "Passenger lift (office block)", "LF-01", "", "Head Office, Abu Dhabi", "01/02/2026", "", 12, "serviced by OEM"),
        (22, "Spreader beam 15T", "SB-15", "15 T", "Quay 4", "TBC", "", 6, "inspection booked"),
        (23, "Wire rope sling 4m", "WRS-77", "3 T", "Mussafah Yard", "28/10/2026", "28/04/2027", 6, ""),
        (24, "Chain pulley block 2T", "CPB-1001", "2 T", "Mussafah Yard", "14/01/2026", "14/01/2027", 12, "duplicate line"),
        (25, "Window cleaning cradle", "WC-09", "500 kg", "Head Office, Abu Dhabi", "02/06/2026", "02/06/2027", 12, ""),
        (26, "Snatch block 10T", "SNB-10", "10 t", "Quay 4", "30/04/2026", "30/04/2027", 12, ""),
        (27, "misc lifting gear", "", "", "Store", "passed", "", "", ""),
        (28, "Hook, eye type 5T", "HK-503", "5 T", "Mussafah Yard", FUTURE, "", 6, "date typo?"),
    ]
    for r, row in enumerate(rows, 5):
        for c, v in enumerate(row, 1): ws.cell(r, c, v)
    ws.cell(len(rows) + 6, 1, "Total items: %d" % len(rows))
    wb.save(OUT / "register_abu_dhabi_alnoor.xlsx")


# ---------------- RAK: bilingual headers, merged title, notes, Excel serials, a Mussafah row ----------------
def rak():
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "RAK"
    ws.merge_cells("A1:H1"); ws["A1"] = "Gulf Stone Quarry LLC - سجل معدات الرفع - Ras Al Khaimah"
    ws["A1"].alignment = Alignment(horizontal="center"); ws["A1"].font = Font(name="Arial", bold=True, size=13)
    hdr = ["الرقم التسلسلي / Serial No", "الوصف / Description", "السعة / SWL", "الموقع / Site", "تاريخ الفحص / Date of Exam",
           "الفترة / Interval", "رقم الشهادة / Cert No", "ملاحظات / Notes"]
    for i, h in enumerate(hdr, 1): ws.cell(3, i, h)
    style(ws, 3, len(hdr))
    rows = [
        ("GS-C001", "Chain block 3T", "3 TON", "Al Hamra Quarry", datetime(2026, 1, 12), "1 year", "RK-0001", ""),
        ("GS-C002", "Chain blk 5T", "5 ton", "Al Hamra Quarry", 46064, "12 months", "RK-0002", "ok per client"),
        ("GS-L003", "Lever hoist 0.75T", "750 kg", "RAKEZ Al Ghail", "2026-03-02", "12M", "RK-0003", ""),
        ("GS-S004", "Webbing sling 2T x 4m", "2T", "RAKEZ Al Ghail", "02/03/2026", "1 year", "RK-0004", "interval copied from chain blocks"),
        ("GS-S005", "Wire rope sling 8mm", "1 t", "Al Hamra Quarry", "15 April 2026", "12 months", "RK-0005", ""),
        ("GS-SH6", "Bow shackle 12T", "12 t", "Al Hamra Quarry", "15 April 2026", "6 months", "RK-0006", ""),
        ("GS-PE07", "Pad-eye (welded to deck)", "6 t", "Port - Saqr", "30.06.26", "12 months", "RK-0007", "client says equipment"),
        ("GS-MB08", "Man basket - crane suspended", "250 kg", "Port - Saqr", "01/08/2026", "6 months", "RK-0008", ""),
        ("GS-W009", "Mobile crane 35 ton", "35 T", "Port - Saqr", "10/09/2026", "12 months", "RK-0009", ""),
        ("GS-W010", "Hoist", "2 T", "Al Hamra Quarry", "10/09/2026", "12 months", "RK-0010", "type unclear"),
        ("GS-HK11", "رافعة شوكية Forklift 7T", "7 T", "Al Hamra Quarry", "05/07/2026", "12 months", "RK-0011", ""),
        ("GS-X012", "Eyebolt M16 x3", "0.3 t", "RAKEZ Al Ghail", "11/11/2026", "", "RK-0012", ""),
        ("GS-M013", "Scissor lift 10m", "320 kg", "Mussafah ICAD 2 (Abu Dhabi branch)", "08/05/2026", "6 months", "AD-0001", "branch in Abu Dhabi"),
        ("GS-C001", "Chain block 3T", "3 TON", "Al Hamra Quarry", datetime(2026, 1, 12), "1 year", "RK-0001", "re-entered"),
        ("", "Lifting clamp 2T", "2 t", "RAKEZ Al Ghail", "20/06/2026", "6 months", "RK-0014", "no serial"),
        ("GS-P015", "Pulley block 2T", "2 t", "Al Hamra Quarry", "20/06/2026", "12 months", "RK-0015", ""),
        ("GS-E016", "Electric chain hoist 1T", "1 t", "RAKEZ Al Ghail", "03/02/2026", "12 months", "RK-0016", ""),
    ]
    for r, row in enumerate(rows, 4):
        for c, v in enumerate(row, 1): ws.cell(r, c, v)
    wb.save(OUT / "register_rak_gulfstone.xlsx")


if __name__ == "__main__":
    abu_dhabi(); rak(); print("generated")
