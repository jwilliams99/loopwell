"""Authenticated applications over one request's generated business records."""

from html import escape

from . import actions, content, persona

APPS = {"dispatch": "shipments", "billing": "invoices"}
PAGE_SIZE = 12


def name_for(path):
    if persona.BUSINESS and path.startswith("/admin/"):
        name = path.split("/", 3)[2]
        if name in APPS:
            return name
    return None


def _status(value):
    return escape(value.replace("_", " ").capitalize())


def _money(record):
    units, cents = divmod(record["amount_cents"], 100)
    return f"{escape(record['currency'])} {units:,}.{cents:02d}"


def _shell(app, title, body, *, current_page="location"):
    company = escape(persona.BUSINESS.company)
    links = "<a href='/admin/'>Operations</a>"
    for name in APPS:
        current = f" aria-current='{current_page}'" if name == app else ""
        links += f"<a href='/admin/{name}/'{current}>{name.title()}</a>"
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>{title} · {company}</title>"
        "<link rel='stylesheet' href='/static/css/applications.css'>"
        f"</head><body class='{app}'>"
        "<a class='skip' href='#main'>Skip to content</a>"
        f"<header><div class='wrap'><strong translate='no'>{company}</strong>"
        f"<nav aria-label='Applications'>{links}<a href='/logout'>Sign out</a></nav>"
        "</div></header><main class='wrap' id='main' tabindex='-1'>"
        f"{body}</main></body></html>"
    )


def _linked(resource, key, world) -> dict:
    """Only follow references from validated generated records."""
    row = content.api_object(resource, key, world)
    if row is None:
        raise ValueError("inconsistent generated business")
    return row


def _customer(order, world):
    customer = _linked("customers", order["customer_id"], world)
    return escape(customer["name"])


def _route(shipment):
    return (
        f"<span class='route' translate='no'>{shipment['origin']}"
        "<span class='track'>to</span>"
        f"{shipment['dest']}</span>"
    )


def _board(orders, world) -> str:
    groups: dict[str, list[str]] = {state: [] for state in actions.TRANSITIONS}
    for order in orders:
        customer = _customer(order, world)
        shipment = _linked("shipments", order["shipment_id"], world)
        key = shipment["id"]
        groups[shipment["state"]].append(
            f"<li><a translate='no' href='/admin/dispatch/{key}'>{_route(shipment)}"
            f"<strong>{customer}</strong><span>{escape(order['goods'])}</span>"
            f"<small translate='no'>{key}</small></a></li>"
        )
    columns = "".join(
        f"<section><h2>{_status(state)} <span>{len(items)}</span></h2>"
        f"<ul>{''.join(items)}</ul></section>"
        for state, items in groups.items()
        if items
    )
    return f"<div class='board'>{columns}</div>"


def _ledger(orders, world):
    rows = []
    for order in orders:
        customer = _customer(order, world)
        invoice = _linked("invoices", order["invoice_id"], world)
        key = invoice["id"]
        rows.append(
            f"<tr><th scope='row' translate='no'><a translate='no' href='/admin/billing/{key}'>{key}</a></th>"
            f"<td>{customer}</td><td>{invoice['date']}</td>"
            f"<td>{_status(invoice['state'])}</td><td>{_money(invoice)}</td></tr>"
        )
    return (
        "<table aria-label='Invoices'><thead><tr><th>Invoice</th><th>Customer</th>"
        "<th>Issued</th><th>Status</th><th>Amount</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def _page_number(query, world):
    values = query.get("page", ["1"])
    raw = values[0]
    if len(values) != 1 or not (raw.isascii() and raw.isdecimal() and len(raw) <= 6):
        return None
    page = int(raw)
    if page < 1 or (page - 1) * PAGE_SIZE >= content.model_for(world).count("orders"):
        return None
    return page


def _index(app, query, world):
    page = _page_number(query, world)
    if page is None:
        return None
    start = (page - 1) * PAGE_SIZE
    batch = content.api_list("orders", str(start), world, PAGE_SIZE)
    title, view = (
        ("Shipment board", _board) if app == "dispatch" else ("Invoice ledger", _ledger)
    )
    links = ""
    if page > 1:
        links += f"<a href='?page={page-1}'>Previous page</a>"
    if batch["next_cursor"]:
        links += f"<a href='?page={page+1}'>Next page</a>"
    last = start + len(batch["items"])
    body = (
        f"<div class='heading'><h1>{title}</h1><nav aria-label='Pages'>"
        f"<span>{start+1}–{last} of {batch['total']}</span>{links}</nav></div>"
        + view(batch["items"], world)
    )
    if links:
        body += f"<nav class='pager' aria-label='Pages'>{links}</nav>"
    return _shell(app, title, body, current_page="page")


def _facts(rows):
    return (
        "<dl>"
        + "".join(
            f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in rows
        )
        + "</dl>"
    )


def _dispatch(shipment, invoice, world):
    key = shipment["id"]
    state = shipment["state"]
    body = f"<h2>{_route(shipment)}</h2>" + _facts(
        [
            ("Shipment status", _status(state)),
            (
                "Invoice",
                f"<a translate='no' href='/admin/billing/{invoice['id']}'>{invoice['id']}</a>",
            ),
        ]
    )
    options = actions.TRANSITIONS[state]
    if options and actions.allowed(world["account"], "shipment"):
        body += content.action_form(
            f"/admin/dispatch/{key}",
            world,
            shipment["revision"],
            options,
            confirm_cancel=True,
        )
    return body


def _billing(shipment, invoice, world):
    payment = _linked("payments", invoice["payment_id"], world)
    return f"<h2>{_money(invoice)}</h2>" + _facts(
        [
            ("Invoice status", _status(invoice["state"])),
            ("Issued", invoice["date"]),
            (
                "Payment",
                f"<a translate='no' href='/admin/payments/{payment['id']}'>{payment['id']}</a>",
            ),
            ("Payment status", _status(payment["state"])),
            ("Payment date", payment["date"]),
            ("Payment amount", _money(payment)),
            (
                "Shipment",
                f"<a translate='no' href='/admin/dispatch/{shipment['id']}'>{shipment['id']}</a>",
            ),
            ("Shipment status", _status(shipment["state"])),
        ]
    )


def conflict(path):
    return _shell(
        "dispatch",
        "Shipment changed",
        "<h1>Shipment changed</h1>"
        "<p>Another update was saved first. Check the latest status before trying again.</p>"
        f"<a class='back' href='{escape(path)}'>Reload shipment</a>",
    )


def render(app, key, query, world):
    if not key:
        return _index(app, query, world)
    item = content.api_object(APPS[app], key, world)
    if not item:
        return None
    order = _linked("orders", item["order_id"], world)
    customer = _customer(order, world)
    shipment = _linked("shipments", order["shipment_id"], world)
    invoice = _linked("invoices", order["invoice_id"], world)
    title = ("Shipment " if app == "dispatch" else "Invoice ") + item["id"]
    view = _dispatch if app == "dispatch" else _billing
    facts = _facts(
        [
            ("Customer", customer),
            ("Goods", escape(order["goods"])),
            (
                "Order",
                f"<a translate='no' href='/admin/orders/{order['id']}'>{order['id']}</a>",
            ),
            ("Order date", order["date"]),
        ]
    )
    number = content.model_for(world).record_number("orders", order["id"])
    page = (number - 1) // PAGE_SIZE + 1
    suffix = f"?page={page}" if page > 1 else ""
    body = (
        f"<a class='back' href='/admin/{app}/{suffix}'>All {APPS[app]}</a>"
        f"<h1 translate='no'>{title}</h1><div class='detail'><section><h2>Order details</h2>{facts}</section>"
        f"<section>{view(shipment,invoice,world)}</section></div>"
    )
    return _shell(app, title, body)
