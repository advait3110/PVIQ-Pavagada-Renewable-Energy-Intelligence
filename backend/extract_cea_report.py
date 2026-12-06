
import csv
import re
from pathlib import Path

import httpx
import pymupdf

REPORT_URL = (
    "https://gen-re.cea.gov.in/public/uploads/"
    "dailyReport/pdf/Report-2026-09-24.pdf"
)

EXPECTED_CAPACITY_MW = 2050.00
OUTPUT_FILE = Path(__file__).parent / "pavagada_cea_generation.csv"


def extract_report():
    print("Downloading official CEA report...")

    response = httpx.get(REPORT_URL, timeout=60)
    response.raise_for_status()

    if not response.content.startswith(b"%PDF"):
        raise ValueError("Downloaded content is not a PDF.")

    pdf = pymupdf.open(
        stream=response.content,
        filetype="pdf"
    )

    try:
        text = "\n".join(page.get_text() for page in pdf)
    finally:
        pdf.close()

    # Locate the Pavagada-specific station entries.
    marker = "PVG_SPRING SOLAR INDIA"
    marker_position = text.upper().find(marker)

    if marker_position == -1:
        raise ValueError(
            "Pavagada station entries not found in CEA report."
        )

    # The park aggregate follows the individual station entries.
    search_text = text[marker_position:]

    aggregate_pattern = re.compile(
        r"2050\.00\s+"
        r"(\d+\.\d+)\s+"
        r"(\d+\.\d+)"
    )

    match = aggregate_pattern.search(search_text)

    if not match:
        raise ValueError(
            "Could not verify the Pavagada aggregate row."
        )

    daily_generation_mu = float(match.group(1))
    cumulative_generation_mu = float(match.group(2))

    if daily_generation_mu < 0 or cumulative_generation_mu < 0:
        raise ValueError("Invalid negative generation value.")

    # Reporting date from the report URL.
    report_date = "2026-09-24"

    print("\nVerified Pavagada report values:")
    print("Date:", report_date)
    print("Capacity:", EXPECTED_CAPACITY_MW, "MW")
    print("Daily generation:", daily_generation_mu, "MU")
    print("September cumulative:", cumulative_generation_mu, "MU")

    # CSV importer accepts generation_mu and converts MU to MWh.
    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)

        writer.writerow([
            "generation_date",
            "generation_mu",
            "source_name",
            "source_url"
        ])

        writer.writerow([
            report_date,
            daily_generation_mu,
            "Central Electricity Authority - Daily Renewable Generation Report",
            REPORT_URL
        ])

    print("\nCSV created successfully:")
    print(OUTPUT_FILE)


if __name__ == "__main__":
    extract_report()
