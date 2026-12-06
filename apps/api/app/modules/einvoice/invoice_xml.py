"""The structured e-invoice (P2.9): a UBL 2.1 invoice or credit note in the UAE PINT-AE profile, built from a
printable tax document. Pure: no database, no network.

The profile identifiers and the tax-category mapping follow the Peppol PINT model that PINT-AE builds on.
The FTA's final technical specification and the chosen provider's own checks may differ in details: those are
adjusted in this one file when the provider is known (open question R26).
"""

import re
from decimal import ROUND_HALF_UP, Decimal
from xml.etree import ElementTree as ET

from app.core.errors import UnprocessableError
from app.modules.documents.printing import PrintDoc, PrintLine

NS_INVOICE = "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
NS_CREDIT = "urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2"
NS_CAC = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
NS_CBC = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
CUSTOMIZATION_ID = "urn:peppol:pint:billing-1@ae-1"
PROFILE_ID = "urn:peppol:bis:billing"
CREDIT_KINDS = ("tax_credit_note", "credit_note")
TWO = Decimal("0.01")

# VAT 201 tax codes to the UBL tax category (S standard, Z zero, E exempt, O out of scope, AE reverse charge).
CATEGORY = {"SR": "S", "SR-B": "S", "ZR": "Z", "EX": "E", "OS": "O", "RC-S": "AE", "RC-G": "AE"}


class InvalidEInvoiceError(UnprocessableError):
    code = "einvoice_invalid"
    title = "This document cannot be sent as an e-invoice yet"


def _money(amount: Decimal) -> str:
    return str(amount.quantize(TWO, rounding=ROUND_HALF_UP))


def _category(line: PrintLine) -> str:
    if line.tax_code in CATEGORY:
        return CATEGORY[line.tax_code]
    return "S" if line.vat_rate > 0 else "Z"


def problems(doc: PrintDoc) -> list[str]:
    """What stops this document being a valid e-invoice, in words a person can act on. Empty: fine."""
    found: list[str] = []
    if not doc.supplier.trn or not re.fullmatch(r"\d{15}", doc.supplier.trn):
        found.append("The seller needs a 15-digit tax registration number (TRN).")
    if not doc.customer.name_en.strip():
        found.append("The customer needs a name.")
    if not doc.lines:
        found.append("There are no lines.")
    if not re.fullmatch(r"[A-Z]{3}", doc.currency):
        found.append("The currency is not a three-letter code.")
    if sum((line.net for line in doc.lines), Decimal(0)) != doc.net_total:
        found.append("The lines do not add up to the net total.")
    if sum((line.vat for line in doc.lines), Decimal(0)) != doc.vat_total:
        found.append("The lines' VAT does not add up to the VAT total.")
    if doc.net_total + doc.vat_total + doc.round_off != doc.total:
        found.append("Net, VAT and rounding do not add up to the total.")
    return found


def _q(tag: str, ns: str) -> str:
    return f"{{{ns}}}{tag}"


def _text(parent: ET.Element, tag: str, value: str, ns: str = NS_CBC, **attrs: str) -> ET.Element:
    element = ET.SubElement(parent, _q(tag, ns), attrs)
    element.text = value
    return element


def _party(parent: ET.Element, holder: str, name: str, trn: str | None, address: list[str]) -> None:
    party = ET.SubElement(ET.SubElement(parent, _q(holder, NS_CAC)), _q("Party", NS_CAC))
    _text(ET.SubElement(party, _q("PartyName", NS_CAC)), "Name", name)
    postal = ET.SubElement(party, _q("PostalAddress", NS_CAC))
    _text(postal, "StreetName", ", ".join(address) or "-")
    _text(ET.SubElement(postal, _q("Country", NS_CAC)), "IdentificationCode", "AE")
    if trn:
        scheme = ET.SubElement(party, _q("PartyTaxScheme", NS_CAC))
        _text(scheme, "CompanyID", trn)
        _text(ET.SubElement(scheme, _q("TaxScheme", NS_CAC)), "ID", "VAT")
    _text(ET.SubElement(party, _q("PartyLegalEntity", NS_CAC)), "RegistrationName", name)


def build(doc: PrintDoc) -> str:
    """The document as UBL XML (UTF-8). Raises ``InvalidEInvoiceError`` listing what is wrong first."""
    issues = problems(doc)
    if issues:
        raise InvalidEInvoiceError("; ".join(issues), problems=issues)
    credit = doc.kind in CREDIT_KINDS
    root_ns = NS_CREDIT if credit else NS_INVOICE
    ET.register_namespace("", root_ns)
    ET.register_namespace("cac", NS_CAC)
    ET.register_namespace("cbc", NS_CBC)
    root = ET.Element(_q("CreditNote" if credit else "Invoice", root_ns))
    _text(root, "CustomizationID", CUSTOMIZATION_ID)
    _text(root, "ProfileID", PROFILE_ID)
    _text(root, "ID", doc.number)
    _text(root, "IssueDate", doc.doc_date.isoformat())
    if doc.due_date and not credit:
        _text(root, "DueDate", doc.due_date.isoformat())
    _text(root, "CreditNoteTypeCode" if credit else "InvoiceTypeCode", "381" if credit else "380")
    _text(root, "DocumentCurrencyCode", doc.currency)
    if credit and doc.original_invoice:
        reference = ET.SubElement(
            ET.SubElement(root, _q("BillingReference", NS_CAC)), _q("InvoiceDocumentReference", NS_CAC)
        )
        _text(reference, "ID", doc.original_invoice)
    _party(root, "AccountingSupplierParty", doc.supplier.name_en, doc.supplier.trn, doc.supplier.address)
    _party(root, "AccountingCustomerParty", doc.customer.name_en, doc.customer.trn, doc.customer.address)

    tax_total = ET.SubElement(root, _q("TaxTotal", NS_CAC))
    _text(tax_total, "TaxAmount", _money(doc.vat_total), currencyID=doc.currency)
    groups: dict[tuple[str, Decimal], list[PrintLine]] = {}
    for line in doc.lines:
        groups.setdefault((_category(line), line.vat_rate), []).append(line)
    for (category, rate), lines in groups.items():
        sub = ET.SubElement(tax_total, _q("TaxSubtotal", NS_CAC))
        _text(sub, "TaxableAmount", _money(sum((x.net for x in lines), Decimal(0))), currencyID=doc.currency)
        _text(sub, "TaxAmount", _money(sum((x.vat for x in lines), Decimal(0))), currencyID=doc.currency)
        cat = ET.SubElement(sub, _q("TaxCategory", NS_CAC))
        _text(cat, "ID", category)
        _text(cat, "Percent", _money(rate))
        _text(ET.SubElement(cat, _q("TaxScheme", NS_CAC)), "ID", "VAT")

    total = ET.SubElement(root, _q("LegalMonetaryTotal", NS_CAC))
    _text(total, "LineExtensionAmount", _money(doc.net_total), currencyID=doc.currency)
    _text(total, "TaxExclusiveAmount", _money(doc.net_total), currencyID=doc.currency)
    _text(total, "TaxInclusiveAmount", _money(doc.net_total + doc.vat_total), currencyID=doc.currency)
    if doc.round_off:
        _text(total, "PayableRoundingAmount", _money(doc.round_off), currencyID=doc.currency)
    _text(total, "PayableAmount", _money(doc.total), currencyID=doc.currency)

    line_tag, qty_tag = (
        ("CreditNoteLine", "CreditedQuantity") if credit else ("InvoiceLine", "InvoicedQuantity")
    )
    for number, line in enumerate(doc.lines, 1):
        row = ET.SubElement(root, _q(line_tag, NS_CAC))
        _text(row, "ID", str(number))
        _text(
            row,
            qty_tag,
            str(line.qty.normalize() if line.qty == line.qty.to_integral() else line.qty),
            unitCode=_unit(line.unit),
        )
        _text(row, "LineExtensionAmount", _money(line.net), currencyID=doc.currency)
        item = ET.SubElement(row, _q("Item", NS_CAC))
        _text(item, "Name", line.name_en or line.name_ar or "-")
        if line.sku:
            _text(ET.SubElement(item, _q("SellersItemIdentification", NS_CAC)), "ID", line.sku)
        tax = ET.SubElement(item, _q("ClassifiedTaxCategory", NS_CAC))
        _text(tax, "ID", _category(line))
        _text(tax, "Percent", _money(line.vat_rate))
        _text(ET.SubElement(tax, _q("TaxScheme", NS_CAC)), "ID", "VAT")
        _text(
            ET.SubElement(row, _q("Price", NS_CAC)),
            "PriceAmount",
            _price(line.unit_price),
            currencyID=doc.currency,
        )

    ET.indent(root)
    return ET.tostring(root, encoding="unicode", xml_declaration=False)


def _price(amount: Decimal) -> str:
    return str(amount.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


# UN/ECE Rec 20 codes for the units traders use; anything else is "one" (C62).
_UNITS = {
    "pcs": "C62",
    "piece": "C62",
    "carton": "CT",
    "box": "BX",
    "kg": "KGM",
    "g": "GRM",
    "m": "MTR",
    "meter": "MTR",
    "metre": "MTR",
    "l": "LTR",
    "litre": "LTR",
    "roll": "RO",
    "dozen": "DZN",
}


def _unit(unit: str | None) -> str:
    return _UNITS.get((unit or "").strip().lower(), "C62")
