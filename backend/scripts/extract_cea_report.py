
import pymupdf
import httpx

REPORT_URL = (
    "https://gen-re.cea.gov.in/public/uploads/"
    "dailyReport/pdf/Report-2026-09-24.pdf"
)


def extract_report():
    print("Downloading official CEA report...")

    response = httpx.get(REPORT_URL, timeout=60)
    response.raise_for_status()

    print("HTTP status:", response.status_code)
    print("Content type:", response.headers.get("content-type"))
    print("Downloaded bytes:", len(response.content))

    if not response.content.startswith(b"%PDF"):
        raise ValueError(
            "The downloaded response is not a PDF file."
        )

    pdf = pymupdf.open(
        stream=response.content,
        filetype="pdf"
    )

    try:
        text = "\n".join(
            page.get_text() for page in pdf
        )

        print("\n========== EXTRACTED PDF TEXT ==========\n")
        print(text[:8000])
        print("\n========== END OF EXTRACTED TEXT ==========\n")

    finally:
        pdf.close()


if __name__ == "__main__":
    extract_report()
