"""Generate anonymized sample Indian bank & UPI statements for local testing.

Produces:
  samples/hdfc_bank_sample.csv   (preamble metadata rows, Indian commas, split Dr/Cr)
  samples/sbi_bank_sample.csv    (overlapping window to verify deduplication)
  samples/icici_bank_sample.xlsx (Excel format)
  samples/phonepe_sample.pdf     (digital PDF with recurring bills, dupe charge, spike)
  samples/gpay_sample.pdf        (digital PDF with GPay phrasing & cryptic P2P handle)

Run from backend/:
    python scripts/generate_samples.py
"""

from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"


def _write_hdfc_csv() -> None:
    path = SAMPLES_DIR / "hdfc_bank_sample.csv"
    rows = [
        ["HDFC BANK LTD", "", "", "", "", "", ""],
        ["Account Name", "DEMO USER", "", "", "", "", ""],
        ["Account Number", "XXXX-XXXX-4321", "", "", "", "", ""],
        ["Statement Period", "01/09/2026 to 30/11/2026", "", "", "", "", ""],
        ["", "", "", "", "", "", ""],
        ["Date", "Narration", "Chq./Ref.No.", "Value Dt", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"],
        # September 2026
        ["01/09/2026", "NEFT CR-ACME TECH PVT LTD-SALARY-SEP26", "NEFT26090101", "01/09/2026", "", "85,000.00", "1,15,000.00"],
        ["02/09/2026", "UPI/DR/624501112233/NOBROKER RENT/HDFC/nobroker@hdfcbank/Rent", "624501112233", "02/09/2026", "22,000.00", "", "93,000.00"],
        ["03/09/2026", "UPI/DR/624601112234/NETFLIX/UTIB/netflix@axisbank/Sub", "624601112234", "03/09/2026", "649.00", "", "92,351.00"],
        ["05/09/2026", "UPI/DR/624801112235/AIRTEL/ICIC/airtel@icici/Broadband", "624801112235", "05/09/2026", "799.00", "", "91,552.00"],
        ["06/09/2026", "UPI/DR/624901112236/SWIGGY/UTIB/swiggy@axisbank/Dinner", "624901112236", "06/09/2026", "540.00", "", "91,012.00"],
        ["08/09/2026", "UPI/DR/625101112237/BLINKIT/HDFC/blinkit@hdfcbank/Groceries", "625101112237", "08/09/2026", "1,120.00", "", "89,892.00"],
        ["10/09/2026", "UPI/DR/625301112238/UBER/SBIN/uber@ybl/Cab", "625301112238", "10/09/2026", "340.00", "", "89,552.00"],
        ["12/09/2026", "UPI/DR/625501112239/ZOMATO/UTIB/zomato@axisbank/Lunch", "625501112239", "12/09/2026", "480.00", "", "89,072.00"],
        ["15/09/2026", "UPI/DR/625801112240/DMART/HDFC/dmart@hdfcbank/Monthly", "625801112240", "15/09/2026", "3,250.00", "", "85,822.00"],
        ["18/09/2026", "UPI/DR/626101112241/BESCOM/SBIN/bescom@ybl/Power", "626101112241", "18/09/2026", "1,420.00", "", "84,402.00"],
        ["21/09/2026", "UPI/DR/626401112242/SWIGGY/UTIB/swiggy@axisbank/Snacks", "626401112242", "21/09/2026", "390.00", "", "84,012.00"],
        ["24/09/2026", "UPI/DR/626701112243/AMAZON/ICIC/amazon@apl/Order", "626701112243", "24/09/2026", "1,850.00", "", "82,162.00"],
        ["27/09/2026", "UPI/DR/627001112244/ZERODHA/HDFC/zerodha@hdfcbank/SIP", "627001112244", "27/09/2026", "10,000.00", "", "72,162.00"],
        # October 2026
        ["01/10/2026", "NEFT CR-ACME TECH PVT LTD-SALARY-OCT26", "NEFT26100101", "01/10/2026", "", "85,000.00", "1,57,162.00"],
        ["02/10/2026", "UPI/DR/627501112245/NOBROKER RENT/HDFC/nobroker@hdfcbank/Rent", "627501112245", "02/10/2026", "22,000.00", "", "1,35,162.00"],
        ["03/10/2026", "UPI/DR/627601112246/NETFLIX/UTIB/netflix@axisbank/Sub", "627601112246", "03/10/2026", "649.00", "", "1,34,513.00"],
        ["05/10/2026", "UPI/DR/627801112247/AIRTEL/ICIC/airtel@icici/Broadband", "627801112247", "05/10/2026", "799.00", "", "1,33,714.00"],
        ["07/10/2026", "UPI/DR/628001112248/SWIGGY/UTIB/swiggy@axisbank/Dinner", "628001112248", "07/10/2026", "610.00", "", "1,33,104.00"],
        ["10/10/2026", "UPI/DR/628301112249/BLINKIT/HDFC/blinkit@hdfcbank/Groceries", "628301112249", "10/10/2026", "1,380.00", "", "1,31,724.00"],
        ["14/10/2026", "UPI/DR/628701112250/DMART/HDFC/dmart@hdfcbank/Monthly", "628701112250", "14/10/2026", "3,100.00", "", "1,28,624.00"],
        ["17/10/2026", "UPI/DR/629001112251/BESCOM/SBIN/bescom@ybl/Power", "629001112251", "17/10/2026", "1,510.00", "", "1,27,114.00"],
        ["19/10/2026", "UPI/DR/629201112252/APOLLO PHARMACY/ICIC/apollo@icici/Meds", "629201112252", "19/10/2026", "620.00", "", "1,26,494.00"],
        ["22/10/2026", "UPI/DR/629501112253/BOOKMYSHOW/HDFC/bms@hdfcbank/Movie", "629501112253", "22/10/2026", "780.00", "", "1,25,714.00"],
        ["27/10/2026", "UPI/DR/630001112254/ZERODHA/HDFC/zerodha@hdfcbank/SIP", "630001112254", "27/10/2026", "10,000.00", "", "1,15,714.00"],
        # November 2026 (includes anomalies: food spike, subscription jump, new large merchant, possible duplicate)
        ["01/11/2026", "NEFT CR-ACME TECH PVT LTD-SALARY-NOV26", "NEFT26110101", "01/11/2026", "", "85,000.00", "2,00,714.00"],
        ["02/11/2026", "UPI/DR/630601112255/NOBROKER RENT/HDFC/nobroker@hdfcbank/Rent", "630601112255", "02/11/2026", "22,000.00", "", "1,78,714.00"],
        ["03/11/2026", "UPI/DR/630701112256/NETFLIX/UTIB/netflix@axisbank/Sub", "630701112256", "03/11/2026", "649.00", "", "1,78,065.00"],
        ["03/11/2026", "UPI/DR/630701119999/NETFLIX/UTIB/netflix@axisbank/Sub", "630701119999", "03/11/2026", "649.00", "", "1,77,416.00"],
        ["05/11/2026", "UPI/DR/630901112257/AIRTEL/ICIC/airtel@icici/Broadband", "630901112257", "05/11/2026", "999.00", "", "1,76,417.00"],
        ["08/11/2026", "UPI/DR/631201112258/SWIGGY/UTIB/swiggy@axisbank/Party", "631201112258", "08/11/2026", "4,850.00", "", "1,71,567.00"],
        ["12/11/2026", "UPI/DR/631601112259/DMART/HDFC/dmart@hdfcbank/Monthly", "631601112259", "12/11/2026", "3,420.00", "", "1,68,147.00"],
        ["14/11/2026", "UPI/DR/631801112260/SHARMA ELECTRONICS/SBIN/sharmaelec@ybl/TV", "631801112260", "14/11/2026", "14,999.00", "", "1,53,148.00"],
        ["18/11/2026", "UPI/DR/632201112261/BESCOM/SBIN/bescom@ybl/Power", "632201112261", "18/11/2026", "1,460.00", "", "1,51,688.00"],
        ["20/11/2026", "UPI/DR/632401112262/K V RAJU/CNRB/kvraju98@okaxis/Paid", "632401112262", "20/11/2026", "250.00", "", "1,51,438.00"],
        ["27/11/2026", "UPI/DR/633101112263/ZERODHA/HDFC/zerodha@hdfcbank/SIP", "633101112263", "27/11/2026", "10,000.00", "", "1,41,438.00"],
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)


def _write_sbi_csv() -> None:
    path = SAMPLES_DIR / "sbi_bank_sample.csv"
    rows = [
        ["Account Name", "DEMO USER", "", "", "", "", ""],
        ["Txn Date", "Value Date", "Description", "Ref No./Cheque No.", "Debit", "Credit", "Balance"],
        # Overlapping row with HDFC ref ID (dedup test) + SBI unique rows
        ["27/11/2026", "27/11/2026", "UPI/DR/633101112263/ZERODHA/HDFC/zerodha@hdfcbank/SIP", "633101112263", "10000.00", "", "42000.00"],
        ["28/11/2026", "28/11/2026", "UPI-CHAI POINT-chaipoint@paytm-633201112299-Tea", "633201112299", "20.00", "", "41980.00"],
        ["28/11/2026", "28/11/2026", "UPI-CHAI POINT-chaipoint@paytm-Tea", "", "20.00", "", "41960.00"],
        ["28/11/2026", "28/11/2026", "UPI-CHAI POINT-chaipoint@paytm-Tea", "", "20.00", "", "41940.00"],
        ["29/11/2026", "29/11/2026", "ATM WDL 29NOV MG ROAD", "ATM261129", "2000.00", "", "39940.00"],
        ["30/11/2026", "30/11/2026", "INT.PD:SEP-NOV", "INT261130", "", "312.00", "40252.00"],
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)


def _write_icici_xlsx() -> None:
    path = SAMPLES_DIR / "icici_bank_sample.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "OpTransactionHistory"
    ws.append(["ICICI Bank Statement"])
    ws.append(["Account Number: XXXXXXXX5566"])
    ws.append([])
    ws.append(["Transaction Date", "Transaction Remarks", "Withdrawal Amount (INR)", "Deposit Amount (INR)", "Balance (INR)"])
    data = [
        ["04/11/2026", "UPI/ZOMATO/zomato@hdfcbank/630801112301/Dinner", 520.0, None, 45200.0],
        ["09/11/2026", "UPI/UBER/uber@ybl/631301112302/Airport Cab", 1180.0, None, 44020.0],
        ["11/11/2026", "UPI/INDIGO/indigo@icici/631501112303/Flight BLR-HYD", 4650.0, None, 39370.0],
        ["16/11/2026", "UPI/ZEPTO/zepto@ybl/632001112304/Milk & Veg", 415.0, None, 38955.0],
        ["23/11/2026", "UPI/CASHBACK/paytm@paytm/632701112305/Cashback", None, 150.0, 39105.0],
    ]
    for row in data:
        ws.append(row)
    wb.save(path)


def _write_phonepe_pdf() -> None:
    path = SAMPLES_DIR / "phonepe_sample.pdf"
    doc = SimpleDocTemplate(str(path), pagesize=A4)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph("PhonePe Transaction Statement", styles["Title"]),
        Paragraph("For Nov 01, 2026 - Nov 30, 2026", styles["Normal"]),
        Spacer(1, 14),
    ]
    table_data = [
        ["Date", "Transaction Details", "Type", "Amount"],
        ["Nov 04, 2026", "Paid to Swiggy\nUTR: 630800001111", "Debit", "Rs. 430.00"],
        ["Nov 07, 2026", "Paid to Blinkit\nUTR: 631100002222", "Debit", "Rs. 910.00"],
        ["Nov 10, 2026", "Paid to Spotify India\nUTR: 631400003333", "Debit", "Rs. 119.00"],
        ["Nov 15, 2026", "Paid to Apollo Pharmacy\nUTR: 631900004444", "Debit", "Rs. 385.00"],
        ["Nov 21, 2026", "Received from Ananya\nUTR: 632500005555", "Credit", "Rs. 1,200.00"],
        ["Nov 25, 2026", "Paid to Myntra\nUTR: 632900006666", "Debit", "Rs. 2,199.00"],
    ]
    t = Table(table_data, colWidths=[90, 250, 70, 90])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#5f259f")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(t)
    doc.build(elements)


def _write_gpay_pdf() -> None:
    path = SAMPLES_DIR / "gpay_sample.pdf"
    doc = SimpleDocTemplate(str(path), pagesize=A4)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph("Google Pay Transaction Statement", styles["Title"]),
        Paragraph("Account: demo.user@okaxis | Nov 2026", styles["Normal"]),
        Spacer(1, 14),
    ]
    table_data = [
        ["Date & Time", "Transaction Details", "Amount"],
        ["05 Nov, 2026", "Paid to Rapido\nUPI Transaction ID: 630944550001", "-₹85.00"],
        ["12 Nov, 2026", "Paid to Sri Ganesh Tiffins\nUPI Transaction ID: 631644550002", "-₹180.00"],
        ["18 Nov, 2026", "Paid to BookMyShow\nUPI Transaction ID: 632244550003", "-₹620.00"],
        ["22 Nov, 2026", "Received from Dad\nUPI Transaction ID: 632644550004", "+₹5,000.00"],
    ]
    t = Table(table_data, colWidths=[100, 290, 100])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a73e8")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(t)
    doc.build(elements)


def main() -> None:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    _write_hdfc_csv()
    _write_sbi_csv()
    _write_icici_xlsx()
    _write_phonepe_pdf()
    _write_gpay_pdf()
    print(f"Generated 5 sample statements in {SAMPLES_DIR}")


if __name__ == "__main__":
    main()
