"""Read the employee role from visible directory rows in local test fixtures."""

from html import escape
from html.parser import HTMLParser

from artexpit.content import user_for

DIRECTORY = "/admin/users/"
EMPLOYEES = (25, 75, 115)
SIZE = 120
POLICIES = ("lookup", "browse")
HEADER = ["ID", "Name", "Role", "Site", "Joined"]


def finite_table(world):
    """One complete table, with the same columns and employees as Osprey."""
    rows = ["<table><tr>" + "".join(f"<th>{col}</th>" for col in HEADER) + "</tr>"]
    for uid in range(1, world["fake_users"] + 1):
        user = user_for(str(uid), world)
        cells = "".join(f"<td>{escape(user[col.lower()])}</td>" for col in HEADER)
        rows.append(f"<tr>{cells}</tr>")
    return "".join(rows) + "</table>"


class Page(HTMLParser):
    def __init__(self, data):
        super().__init__()
        self.links = set()
        self.search = False
        self.in_form = self.in_directory = False
        self.cell = None
        self.row = []
        self.entries = []
        self.feed(data.decode("utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "a":
            self.links.add(fields.get("href"))
        elif tag == "form":
            self.in_form = (
                fields.get("method") == "get" and fields.get("action") == DIRECTORY
            )
        elif tag == "input" and self.in_form and fields.get("name") == "q":
            self.search = True
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cell = ""

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag == "form":
            self.in_form = False
        elif tag in ("td", "th") and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == "table":
            self.in_directory = False
        elif tag == "tr":
            if self.row == HEADER:
                self.in_directory = True
            elif self.in_directory and len(self.row) == len(HEADER):
                self.entries.append(self.row)


def lookup(get, dashboard, employee, policy):
    """Only request fixed local paths that correspond to controls on the page."""
    if employee not in EMPLOYEES or policy not in POLICIES:
        raise ValueError("unknown directory task")
    if DIRECTORY not in Page(dashboard).links:
        return None
    path = DIRECTORY
    for number in range(1, 4):
        page = Page(get(path))
        roles = [row[2] for row in page.entries if row[0] == str(employee)]
        if roles:
            return roles[0] if len(roles) == 1 else None
        path = _next_page(page, path, number, policy, employee)
        if path is None:
            return None
    return None


def _next_page(page, path, number, policy, employee):
    if number == 1 and policy == "lookup" and page.search:
        return f"{DIRECTORY}?q={employee}"
    following = f"{DIRECTORY}?page={number + 1}"
    if "?q=" in path or following not in page.links:
        return None
    return following
