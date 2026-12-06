"""E-invoicing (P2.9): the structured invoice, its checks, and submission through the provider adapter."""

from datetime import date
from decimal import Decimal
from xml.etree import ElementTree as ET

import pytest
from httpx import AsyncClient

from app.modules.documents.printing import PrintDoc, PrintLine, PrintParty
from app.modules.einvoice import invoice_xml
from app.modules.einvoice.invoice_xml import InvalidEInvoiceError
from tests.api_helpers import bearer
from tests.test_pricing_api import ok
from tests.test_roles_api import add_member, login
from tests.test_sales_api import seller

CBC = "{urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2}"
CAC = "{urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2}"


def doc(**override: object) -> PrintDoc:
    base: dict[str, object] = {
        "kind": "tax_invoice",
        "number": "INV-2026-00001",
        "doc_date": date(2026, 11, 29),
        "due_date": date(2026, 12, 29),
        "currency": "AED",
        "supplier": PrintParty("Al Noor Trading", "النور", "100000000000003", ["Deira"]),
        "customer": PrintParty("Ali Traders", "علي", "100000000000011", ["Sharjah"]),
        "lines": [
            PrintLine(
                "Cotton",
                "قطن",
                "SKU1",
                Decimal("3"),
                "meter",
                Decimal("10.0000"),
                Decimal("30.00"),
                Decimal("5"),
                Decimal("1.50"),
                Decimal("31.50"),
                "SR",
            ),
            PrintLine(
                "Export cloth",
                "قماش",
                "SKU2",
                Decimal("2"),
                "pcs",
                Decimal("20.0000"),
                Decimal("40.00"),
                Decimal("0"),
                Decimal("0.00"),
                Decimal("40.00"),
                "ZR",
            ),
        ],
        "net_total": Decimal("70.00"),
        "vat_total": Decimal("1.50"),
        "round_off": Decimal("0.00"),
        "total": Decimal("71.50"),
    }
    return PrintDoc(**{**base, **override})  # type: ignore[arg-type]


def text(root: ET.Element, path: str) -> str | None:
    found = root.find(path)
    return found.text if found is not None else None


def test_an_invoice_is_built_as_ubl_with_both_parties_the_tax_split_and_the_totals() -> None:
    root = ET.fromstring(invoice_xml.build(doc()))  # noqa: S314 - our own output
    assert root.tag.endswith("}Invoice")
    assert text(root, f"{CBC}CustomizationID") == "urn:peppol:pint:billing-1@ae-1"
    assert text(root, f"{CBC}InvoiceTypeCode") == "380"
    assert text(root, f"{CBC}ID") == "INV-2026-00001"
    seller = f"{CAC}AccountingSupplierParty/{CAC}Party/{CAC}PartyTaxScheme/{CBC}CompanyID"
    buyer = f"{CAC}AccountingCustomerParty/{CAC}Party/{CAC}PartyTaxScheme/{CBC}CompanyID"
    assert (text(root, seller), text(root, buyer)) == ("100000000000003", "100000000000011")
    categories = {
        (
            text(sub, f"{CAC}TaxCategory/{CBC}ID"),
            text(sub, f"{CBC}TaxableAmount"),
            text(sub, f"{CBC}TaxAmount"),
        )
        for sub in root.iterfind(f"{CAC}TaxTotal/{CAC}TaxSubtotal")
    }
    assert categories == {("S", "30.00", "1.50"), ("Z", "40.00", "0.00")}
    assert text(root, f"{CAC}LegalMonetaryTotal/{CBC}PayableAmount") == "71.50"
    lines = root.findall(f"{CAC}InvoiceLine")
    assert [text(x, f"{CBC}InvoicedQuantity") for x in lines] == ["3", "2"]
    assert [x.find(f"{CBC}InvoicedQuantity").get("unitCode") for x in lines] == ["MTR", "C62"]  # type: ignore[union-attr]


def test_a_return_is_a_credit_note_naming_the_invoice_it_corrects() -> None:
    root = ET.fromstring(invoice_xml.build(doc(kind="tax_credit_note", original_invoice="INV-2026-00001")))  # noqa: S314 - our own output
    assert root.tag.endswith("}CreditNote")
    assert text(root, f"{CBC}CreditNoteTypeCode") == "381"
    assert text(root, f"{CAC}BillingReference/{CAC}InvoiceDocumentReference/{CBC}ID") == "INV-2026-00001"
    assert root.find(f"{CAC}CreditNoteLine") is not None


def test_special_characters_are_escaped_not_injected() -> None:
    risky = doc(customer=PrintParty("A & B <script>", "ع", "100000000000011", []))
    xml = invoice_xml.build(risky)
    assert "<script>" not in xml
    root = ET.fromstring(xml)  # noqa: S314 - our own output
    name = f"{CAC}AccountingCustomerParty/{CAC}Party/{CAC}PartyName/{CBC}Name"
    assert text(root, name) == "A & B <script>"


@pytest.mark.parametrize(
    ("override", "reason"),
    [
        ({"supplier": PrintParty("S", "س", None, [])}, "TRN"),
        ({"supplier": PrintParty("S", "س", "123", [])}, "TRN"),
        ({"customer": PrintParty(" ", "", None, [])}, "customer"),
        ({"net_total": Decimal("71.00")}, "net total"),
        ({"vat_total": Decimal("2.00")}, "VAT"),
        ({"total": Decimal("80.00")}, "total"),
        ({"currency": "dirham"}, "currency"),
        ({"lines": []}, "no lines"),
    ],
)
def test_a_document_that_is_not_a_valid_invoice_is_refused_with_the_reason(
    override: dict[str, object], reason: str
) -> None:
    with pytest.raises(InvalidEInvoiceError) as error:
        invoice_xml.build(doc(**override))
    assert reason.lower() in str(error.value.extra["problems"]).lower()


async def test_a_posted_invoice_is_prepared_sent_and_can_be_downloaded(client: AsyncClient) -> None:
    s = await seller(client)
    await ok(await client.patch(f"/parties/{s.customer}", json={"trn": "100000000000011"}, headers=s.h))
    inv = await s.post(s.doc("sales_invoice", [s.line("3", unit_price="10.50")], price_mode="vat_inclusive"))

    sent = await ok(await client.post(f"/einvoice/documents/{inv['id']}/submit", headers=s.h), 201)
    assert (sent["status"], sent["provider"], sent["attempts"], sent["number"]) == (
        "sent",
        "recording",
        1,
        inv["number"],
    )
    assert sent["external_id"].startswith("REC-")
    xml = await client.get(f"/einvoice/submissions/{sent['id']}/xml", headers=s.h)
    assert xml.headers["content-type"].startswith("application/xml")
    assert inv["number"] in xml.text
    again = await ok(await client.post(f"/einvoice/documents/{inv['id']}/submit", headers=s.h), 201)
    assert (again["id"], again["attempts"]) == (sent["id"], 2)  # one submission per document, re-sent
    listed = await ok(
        await client.get("/einvoice/submissions", params={"business_id": s.shop.business_id}, headers=s.h)
    )
    assert [x["id"] for x in listed] == [sent["id"]]


async def test_a_draft_or_an_invoice_without_a_seller_trn_is_refused(client: AsyncClient) -> None:
    s = await seller(client)
    draft = await ok(
        await client.post(
            "/sales-documents", json=s.doc("sales_invoice", [s.line("1", unit_price="10")]), headers=s.h
        ),
        201,
    )
    refused = await client.post(f"/einvoice/documents/{draft['id']}/submit", headers=s.h)
    assert (refused.status_code, refused.json()["code"]) == (409, "not_printable")


async def test_the_view_only_accountant_reads_e_invoices_but_cannot_send_them(client: AsyncClient) -> None:
    s = await seller(client, "einv-audit@shop.ae")
    await ok(await client.patch(f"/parties/{s.customer}", json={"trn": "100000000000011"}, headers=s.h))
    inv = await s.post(s.doc("sales_invoice", [s.line("3", unit_price="10.50")], price_mode="vat_inclusive"))
    sent = await ok(await client.post(f"/einvoice/documents/{inv['id']}/submit", headers=s.h), 201)
    await add_member(client, s.shop, "auditor@firm.ae", "auditor")
    auditor = bearer(await login(client, "auditor@firm.ae"))
    assert (await client.get(f"/einvoice/submissions/{sent['id']}/xml", headers=auditor)).status_code == 200
    assert (await client.get(f"/einvoice/submissions/{sent['id']}", headers=auditor)).status_code == 200
    assert (await client.post(f"/einvoice/documents/{inv['id']}/submit", headers=auditor)).status_code == 403
    again = await client.post(f"/einvoice/submissions/{sent['id']}/resend", headers=auditor)
    assert again.status_code == 403
