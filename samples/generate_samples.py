"""Generate 3 realistic synthetic contract PDFs for LeaseGuard testing & demos."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

OUT_DIR = Path(__file__).resolve().parent


def _write_pdf(filename: str, title: str, subtitle: str, sections: list[tuple[str, str]]) -> None:
    path = OUT_DIR / filename
    doc = SimpleDocTemplate(
        str(path),
        pagesize=letter,
        leftMargin=56,
        rightMargin=56,
        topMargin=56,
        bottomMargin=56,
        title=title,
    )
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Title"], fontSize=17, spaceAfter=6, alignment=0)
    sub = ParagraphStyle("Sub", parent=styles["Normal"], fontSize=9.5, textColor="#555555", spaceAfter=18)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=11.5, spaceBefore=12, spaceAfter=4)
    body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=10, leading=14.5, spaceAfter=8)

    story = [Paragraph(title, h1), Paragraph(subtitle, sub)]
    for heading, text in sections:
        story.append(Paragraph(heading, h2))
        story.append(Paragraph(text, body))
        story.append(Spacer(1, 4))
    doc.build(story)
    print(f"Generated {path.name}")


def main() -> None:
    _write_pdf(
        "apartment_lease.pdf",
        "RESIDENTIAL LEASE AGREEMENT",
        "Synthetic Demo Document · Indiranagar Residences, Bengaluru · 11-Month Term",
        [
            (
                "1. Rent & Monthly Payment",
                "Tenant agrees to pay monthly base rent of Rs. 42,000 on or before the 5th day of each calendar month via bank transfer. "
                "A late fee of Rs. 1,500 per day shall accrue automatically if payment is delayed past the due date.",
            ),
            (
                "2. Security Deposit & Forfeiture",
                "Tenant shall deposit Rs. 2,50,000 (approximately 6 months rent) as security deposit. Landlord may deduct up to 100% of "
                "the security deposit at Landlord's sole discretion for repainting, ordinary wear and tear, or early vacating without itemized receipts.",
            ),
            (
                "3. Automatic Renewal & Lock-In",
                "This lease includes a mandatory 9-month lock-in period and shall automatically renew for an additional 11-month term at a "
                "12% annual rent escalation unless Tenant delivers written notice by registered post at least 90 days prior to expiry.",
            ),
            (
                "4. Right of Entry & Privacy",
                "Landlord and Landlord's agents reserve the unrestricted right to enter the premises at any time without prior notice to "
                "conduct inspections, repairs, or showings to prospective tenants.",
            ),
            (
                "5. Early Termination Penalty",
                "If Tenant terminates prior to expiration for any reason including relocation, Tenant shall forfeit the entire security deposit "
                "and remain liable for three additional months of base rent as liquidated damages.",
            ),
        ],
    )

    _write_pdf(
        "swe_offer_letter.pdf",
        "EMPLOYMENT OFFER LETTER",
        "Synthetic Demo Document · Acme Cloud Technologies Pvt. Ltd. · Senior Software Engineer",
        [
            (
                "1. Compensation & Equity Vesting",
                "Base salary shall be $145,000 USD annually, paid semi-monthly. You will receive 12,000 RSUs subject to a 4-year vesting "
                "schedule with a 1-year cliff. All equity grants remain contingent upon board approval and continuous active employment.",
            ),
            (
                "2. Post-Employment Non-Compete",
                "For a period of 24 months following termination for any reason, Employee shall not directly or indirectly work for, advise, "
                "or invest in any software, cloud infrastructure, or AI company anywhere in the world.",
            ),
            (
                "3. Intellectual Property & Side Projects",
                "Employee irrevocably assigns to Company all right, title, and interest in any inventions, open-source software, tools, or code "
                "created during the term of employment, including work performed outside working hours using personal equipment and unrelated to Company business.",
            ),
            (
                "4. At-Will Termination & Clawback",
                "Employment may be terminated by Company immediately without cause or severance. If Employee resigns within 24 months, "
                "Employee must repay 100% of signing bonus and relocation reimbursement on a gross pre-tax basis.",
            ),
            (
                "5. Governing Law & Arbitration",
                "Any dispute arising out of this Agreement shall be resolved exclusively via binding individual arbitration in Delaware, "
                "and Employee waives all rights to participate in class or collective proceedings.",
            ),
        ],
    )

    _write_pdf(
        "freelance_nda.pdf",
        "MUTUAL NON-DISCLOSURE & SERVICES ADDENDUM",
        "Synthetic Demo Document · Independent Contractor Engagement",
        [
            (
                "1. Confidentiality Term",
                "Receiving Party shall hold all Confidential Information in strict confidence in perpetuity and shall not disclose it to "
                "any third party, even after the business relationship concludes or information becomes independently developed.",
            ),
            (
                "2. Unlimited Liability & Indemnity",
                "Contractor agrees to indemnify, defend, and hold harmless Client against all claims, consequential damages, lost profits, "
                "and attorney fees with no cap on total liability, regardless of contract fee received.",
            ),
            (
                "3. Payment Terms & Scope Creep",
                "Client shall pay undisputed invoices within Net-90 days after final acceptance at Client's sole subjective satisfaction. "
                "Client may request unlimited revisions to deliverables without additional compensation.",
            ),
            (
                "4. Non-Solicitation",
                "For 36 months after termination, Contractor shall not solicit or perform services for any past, present, or prospective "
                "customer of Client identified through publicly available sources.",
            ),
        ],
    )


if __name__ == "__main__":
    main()
