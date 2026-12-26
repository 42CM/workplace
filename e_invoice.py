"""Electronic invoice (from 2.3.0): the content of an issued invoice as XRechnung 3.0 in the syntax UBL 2.1 (European standard EN 16931).

Pure function: content of invoices.py in, XML text out. The file alone is a complete invoice in the sense of § 14 UStG; the Word or PDF
file next to it only shows the same content to people. XRechnung 4.0 is announced for 2027, then the two identifiers below change.
"""
import xml.etree.ElementTree as ET
from decimal import Decimal

CUSTOMIZATION = "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0"
PROFILE = "urn:fdc:peppol.eu:2017:poacc:billing:01:1.0"
CAC, CBC = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2", "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
UBL = "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
UNIT = {"hour": "HUR", "day": "DAY", "piece": "C62"}
INVOICE, CORRECTION, PARTIAL = "380", "384", "326"


def _amount(cents):
    return str((Decimal(int(cents)) / 100).quantize(Decimal("0.01")))


def _add(up, path, text=None, **attrs):
    """Adds „cac:Party/cbc:Name“ below up, every step new, and returns the last one. Empty texts add nothing."""
    if text is not None and str(text).strip() == "":
        return None
    for step in path.split("/"):
        ns, tag = step.split(":")
        up = ET.SubElement(up, "{%s}%s" % (CAC if ns == "cac" else CBC, tag))
    if text is not None:
        up.text = str(text)
    for a, x in attrs.items():
        up.set(a, x)
    return up


def _address(party, a):
    p = _add(party, "cac:PostalAddress")
    _add(p, "cbc:StreetName", a.get("street") or "")
    _add(p, "cbc:AdditionalStreetName", a.get("unit") or "")
    _add(p, "cbc:CityName", a["city"])
    _add(p, "cbc:PostalZone", a["postcode"])
    _add(p, "cac:Country/cbc:IdentificationCode", "DE")


def build(o):
    """o: content of an invoice, see invoices.content()."""
    for prefix, uri in (("", UBL), ("cac", CAC), ("cbc", CBC)):
        ET.register_namespace(prefix, uri)
    root, s, b = ET.Element("{%s}Invoice" % UBL), o["seller"], o["buyer"]
    _add(root, "cbc:CustomizationID", CUSTOMIZATION)
    _add(root, "cbc:ProfileID", PROFILE)
    _add(root, "cbc:ID", o["number"])
    _add(root, "cbc:IssueDate", o["issued_on"])
    _add(root, "cbc:DueDate", o["due_on"] or "")
    _add(root, "cbc:InvoiceTypeCode", CORRECTION if o.get("cancels") else PARTIAL if o.get("kind") == "interim" else INVOICE)
    money = lambda cents: _amount(cents).replace(".", ",") + " EUR"
    paid = ["Zwischenrechnung %s vom %s: erhalten netto %s, Umsatzsteuer %s, brutto %s" % (d["number"], ".".join(reversed(d["issued_on"].split("-"))), money(d["paid_net_cents"]), money(d["paid_vat_cents"]), money(d["paid_cents"]))
            for d in o.get("deductions") or []]
    for t in (o.get("reason") and "Stornierung: " + o["reason"], "Schlussrechnung über die gesamte Leistung. Abgezogen sind: %s." % "; ".join(paid) if paid else "",
              o.get("services") and "Leistungen des Auftrags: " + ", ".join(o["services"]), o["note"]):
        _add(root, "cbc:Note", t or "")
    _add(root, "cbc:DocumentCurrencyCode", "EUR")
    _add(root, "cbc:BuyerReference", b.get("reference") or o["order_number"] or b["name"])
    if o["period_from"] and o["period_to"]:
        p = _add(root, "cac:InvoicePeriod")
        _add(p, "cbc:StartDate", o["period_from"])
        _add(p, "cbc:EndDate", o["period_to"])
    if o["order_number"]:
        _add(root, "cac:OrderReference/cbc:ID", o["order_number"])
    if o.get("cancels"):
        d = _add(root, "cac:BillingReference/cac:InvoiceDocumentReference")
        _add(d, "cbc:ID", o["cancels"]["number"])
        _add(d, "cbc:IssueDate", o["cancels"]["issued_on"])
    for x in (o.get("deductions") or []) if not o.get("cancels") else []:
        d = _add(root, "cac:BillingReference/cac:InvoiceDocumentReference")
        _add(d, "cbc:ID", x["number"])
        _add(d, "cbc:IssueDate", x["issued_on"])
    # seller
    p = _add(root, "cac:AccountingSupplierParty/cac:Party")
    _add(p, "cbc:EndpointID", s["email"], schemeID="EM")
    if not s.get("vat_id"):
        _add(p, "cac:PartyIdentification/cbc:ID", s["tax_number"])
    _add(p, "cac:PartyName/cbc:Name", s.get("company") or s["name"])
    _address(p, s)
    for number, scheme in ((s.get("vat_id"), "VAT"), (s.get("tax_number"), "FC")):
        if number:
            t = _add(p, "cac:PartyTaxScheme")
            _add(t, "cbc:CompanyID", number)
            _add(t, "cac:TaxScheme/cbc:ID", scheme)
    _add(p, "cac:PartyLegalEntity/cbc:RegistrationName", s.get("company") or s["name"])
    x = _add(p, "cac:Contact")
    _add(x, "cbc:Name", s["name"])
    _add(x, "cbc:Telephone", s["phone"])
    _add(x, "cbc:ElectronicMail", s["email"])
    # buyer
    p = _add(root, "cac:AccountingCustomerParty/cac:Party")
    if b.get("email"):
        _add(p, "cbc:EndpointID", b["email"], schemeID="EM")
    else:
        _add(p, "cbc:EndpointID", b["reference"], schemeID="0204")
    _add(p, "cac:PartyName/cbc:Name", b["name"])
    _address(p, b)
    if b.get("vat_id"):
        t = _add(p, "cac:PartyTaxScheme")
        _add(t, "cbc:CompanyID", b["vat_id"])
        _add(t, "cac:TaxScheme/cbc:ID", "VAT")
    _add(p, "cac:PartyLegalEntity/cbc:RegistrationName", b["name"])
    if b.get("contact"):
        _add(p, "cac:Contact/cbc:Name", b["contact"])
    m = _add(root, "cac:PaymentMeans")
    _add(m, "cbc:PaymentMeansCode", "58")
    _add(m, "cbc:PaymentID", o["number"])
    a = _add(m, "cac:PayeeFinancialAccount")
    _add(a, "cbc:ID", s["iban"].replace(" ", ""))
    _add(a, "cbc:Name", s.get("account_holder") or s.get("company") or s["name"])
    if s.get("bic"):
        _add(a, "cac:FinancialInstitutionBranch/cbc:ID", s["bic"])
    if o["terms"]:
        _add(root, "cac:PaymentTerms/cbc:Note", o["terms"])
    category = lambda percent: "S" if percent else "E"
    total = _add(root, "cac:TaxTotal")
    _add(total, "cbc:TaxAmount", _amount(o["vat_cents"]), currencyID="EUR")
    for r in o["taxes"]:
        t = _add(total, "cac:TaxSubtotal")
        _add(t, "cbc:TaxableAmount", _amount(r["net_cents"]), currencyID="EUR")
        _add(t, "cbc:TaxAmount", _amount(r["vat_cents"]), currencyID="EUR")
        g = _add(t, "cac:TaxCategory")
        _add(g, "cbc:ID", category(r["percent"]))
        _add(g, "cbc:Percent", "%g" % r["percent"])
        if not r["percent"]:
            _add(g, "cbc:TaxExemptionReason", o["exempt"])
        _add(g, "cac:TaxScheme/cbc:ID", "VAT")
    t = _add(root, "cac:LegalMonetaryTotal")
    for tag, cents in (("LineExtensionAmount", "net_cents"), ("TaxExclusiveAmount", "net_cents"), ("TaxInclusiveAmount", "gross_cents"), ("PrepaidAmount", "prepaid_cents"), ("PayableAmount", "due_cents")):
        if cents in o or cents == "due_cents":
            _add(t, "cbc:" + tag, _amount(o.get(cents, o["gross_cents"])), currencyID="EUR")
    for i, l in enumerate(o["lines"], 1):
        n = _add(root, "cac:InvoiceLine")
        _add(n, "cbc:ID", str(i))
        _add(n, "cbc:InvoicedQuantity", "%s" % Decimal(str(l["quantity"])).normalize().__format__("f"), unitCode=UNIT[l["unit"]])
        _add(n, "cbc:LineExtensionAmount", _amount(l["net_cents"]), currencyID="EUR")
        x = _add(n, "cac:Item")
        _add(x, "cbc:Name", l["text"][:250])
        g = _add(x, "cac:ClassifiedTaxCategory")
        _add(g, "cbc:ID", category(l["vat_percent"]))
        _add(g, "cbc:Percent", "%g" % l["vat_percent"])
        _add(g, "cac:TaxScheme/cbc:ID", "VAT")
        _add(n, "cac:Price/cbc:PriceAmount", _amount(l["price_cents"]), currencyID="EUR")
    ET.indent(root)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"
