"""Official release schedules. Publication and data availability require separate evidence."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from io import BytesIO
import json
import re
from urllib.request import Request, build_opener

from .calendar import EASTERN, calendar_payload, eastern_utc_offset, validate_events
from .catalog import indicators
from .fred import NoRedirect, ResearchError, canonical, digest, utc_now

BEA = "https://www.bea.gov/news/schedule/ics/online-calendar-subscription.ics"
CENSUS = "https://www.census.gov/economic-indicators/calendar-listview.html"
BLS = "https://www.bls.gov/schedule/{year}/home.htm"
FEDERAL = "https://www.census.gov/economic-indicators/econcards/assets/pdf/censusreleaseglance_{year}.pdf"
QUARTERS = ("First", "Second", "Third", "Fourth")


def _download(url):
    request = Request(url, headers={"User-Agent": "MacroResearchApp/1.0"})
    with build_opener(NoRedirect()).open(request, timeout=15) as response:
        data = response.read(3_000_001)
        if response.status != 200 or not data or len(data) > 3_000_000:
            raise ResearchError("Incomplete or oversized release calendar")
        return data


class _Rows(HTMLParser):
    def __init__(self, raw):
        super().__init__()
        if b"</table>" not in raw.lower():
            raise ValueError("Incomplete schedule table")
        self.rows = []
        self.row = []
        self.cell = None
        self.feed(raw.decode("utf-8-sig"))
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        if tag in ("td", "th"):
            self.cell = []

    def handle_data(self, text):
        if self.cell is not None:
            self.cell.append(text)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append(" ".join(" ".join(self.cell).split()))
            self.cell = None
        if tag == "tr" and self.row:
            self.rows.append(self.row)
            self.row = []


def _period(text):
    text = text.removeprefix("Annual ")
    for i, name in enumerate(QUARTERS, 1):
        match = re.fullmatch(name + r" Quarter (\d{4})", text)
        if match:
            return f"{match[1]} Q{i}"
    return text


def census_rows(raw):
    for row in _Rows(raw).rows:
        if len(row) < 4 or not re.fullmatch(r"[A-Z][a-z]+ \d{1,2}, \d{4}", row[1]):
            continue
        name, day, clock, period = row[:4]
        name = name.split(" (")[0].replace("Manufacturers'", "Manufacturers")
        name = name.replace("Quarterly Financial Report--", "Quarterly Financial Report: ")
        name = name.replace("Wholesale Trade, and Selected", "Wholesale Trade and Selected")
        if name.startswith("Advance Report on Durable Goods"):
            name = "Advance Report on Durable Goods"
        stamp = datetime.strptime(day + " " + clock, "%B %d, %Y %I:%M %p")
        yield name, stamp.date(), stamp.strftime("%H:%M"), _period(period), None


def bls_rows(raw):
    for row in _Rows(raw).rows:
        text = " ".join(row)
        match = re.fullmatch(r"\w+day, (\w+ \d{1,2}, \d{4}) (\d{1,2}:\d{2} [AP]M) (.+) for (.+)", text)
        if not match:
            continue
        day, clock, name, period = match.groups()
        stamp = datetime.strptime(day + " " + clock, "%B %d, %Y %I:%M %p")
        stage = "preliminary" if name == "Productivity and Costs (P)" else None
        name = name.split(" (")[0].removeprefix("Quarterly Data Series on ")
        yield name, stamp.date(), stamp.strftime("%H:%M"), _period(period), stage


def bea_rows(raw):
    text = re.sub(r"\r?\n[ \t]", "", raw.decode("utf-8-sig")).replace("\r\n", "\n")
    if not text.startswith("BEGIN:VCALENDAR") or not text.strip().endswith("END:VCALENDAR"):
        raise ValueError("Incomplete BEA calendar")
    for block in text.split("BEGIN:VEVENT\n")[1:]:
        if "END:VEVENT" not in block:
            raise ValueError("Incomplete BEA event")
        fields = {}
        for line in block.split("END:VEVENT")[0].splitlines():
            key, _, value = line.partition(":")
            fields[key.split(";")[0]] = value.replace(r"\,", ",").replace(r"\;", ";")
        if fields.get("STATUS") == "CANCELLED":
            continue
        name = " ".join(fields["SUMMARY"].split())
        if name.startswith("U.S. International Trade in Goods and Services"):
            continue  # Joint publication, tracked from Census.
        utc = datetime.strptime(fields["DTSTART"], "%Y%m%dT%H%M%SZ")
        stamp = utc + eastern_utc_offset(utc.date())
        quarter = re.search(r"([1-4])(?:st|nd|rd|th) Quarter( and Year)? (\d{4})", name)
        if quarter:
            period = f"{quarter[3]} Q{quarter[1]}"
            if quarter[2]:
                period += " and year " + quarter[3]
            estimate = re.search(r"(Advance|Second|Third) Estimate", name, re.I)
            if name.startswith(("GDP ", "Gross Domestic Product")) and estimate:
                name = "Gross Domestic Product, " + estimate[0].lower()
            else:
                name = name.split(", ")[0]
        else:
            name, _, period = name.rpartition(", ")
            if name == "Real Consumer Spending by State and Real Personal Income by State":
                name = "Real Personal Consumption Expenditures by State and Real Personal Income by State"
        yield name, stamp.date(), stamp.strftime("%H:%M"), period, None


def federal_rows(raw, year):
    """The OMB annual grid supplies dates only. Never extrapolate a time from another month."""
    from pypdf import PdfReader
    if not raw.startswith(b"%PDF"):
        raise ValueError("Expected a federal schedule PDF")
    reader = PdfReader(BytesIO(raw))
    if len(reader.pages) > 20:
        raise ValueError("Unexpected federal schedule size")
    for page in reader.pages:
        text = " ".join(page.extract_text().split())
        if "BUREAU OF LABOR STATISTICS" in text and "The Employment Situation" in text:
            break
    else:
        raise ValueError("Missing labor table")
    if (f"PRINCIPAL FEDERAL ECONOMIC INDICATORS FOR {year}" not in text or
            "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC" not in text):
        raise ValueError("Wrong year or missing month columns")
    labels = ("The Employment Situation", "Producer Price Indexes", "Consumer Price Index",
              "Real Earnings", "Productivity and Costs", "Employment Cost Index",
              "U.S. Import and Export Price Indexes")
    for label in labels:
        line = text.split(label + " (", 1)[1].split(")", 1)[1].strip()
        name = {"The Employment Situation": "Employment Situation",
                "Producer Price Indexes": "Producer Price Index"}.get(label, label)
        cells = line.split()
        for month in range(1, 13):
            cell = cells.pop(0)
            if cell == "--":
                continue
            day = date(year, month, int(cell))
            previous = day.replace(day=1) - timedelta(days=1)
            period = previous.strftime("%B %Y")
            stage = None
            if name == "Productivity and Costs":
                q = re.fullmatch(r"([1-4])Q['\u2019](\d{2})", cells.pop(0))
                if not q or month % 3 == 1:
                    raise ValueError("Unexpected productivity quarter")
                period = f"20{q[2]} Q{q[1]}"
                stage = "preliminary" if month % 3 == 2 else "revised"
            if name == "Employment Cost Index":
                period = f"{previous.year} Q{(previous.month-1)//3+1}"
            yield name, day, None, period, stage


def _key(event):
    return (event["agency"], event["name"], event["reference_period"], event["stage"])


def _read_year(rows, agency, year, url, checked, templates, ids):
    events = []
    for name, day, clock, period, stage in rows:
        template = templates.get((agency, name))
        if day.year != year or not template:
            continue
        stage = stage or template["stage"]
        if not re.fullmatch(r"(?:[A-Z][a-z]+ (?:and [A-Z][a-z]+ )?)?\d{4}(?: Q[1-4](?: and year \d{4})?)?", period):
            continue
        event = dict(template, date=day.isoformat(), time=clock, timezone=EASTERN if clock else None,
                     reference_period=period, stage=stage, source_url=url, source_checked_at=checked[:10],
                     publication_status="scheduled", published_at=None, provider_data_status="unknown",
                     data_retrieved_at=None)
        event["id"] = agency.lower() + "-" + digest(canonical(_key(event)))[:20]
        events.append(event)
    # Reject empty pages, access-denied HTML and partial annual tables.
    if len(events) < {"BEA": 12, "BLS": 48, "Census": 72}[agency]:
        raise ValueError("Incomplete schedule")
    if len({e["date"][5:7] for e in events}) < 10:
        raise ValueError("Insufficient calendar coverage")
    return validate_events(events, ids)


def _inputs(root):
    ids = {s["id"] for s in indicators()}
    base = calendar_payload(root, ids)
    return base, {(e["agency"], e["name"]): e for e in base["events"]}, ids


def _store(db, agency, year, url, raw, checked, events):
    with db.connect() as conn:
        conn.execute("""INSERT OR REPLACE INTO calendar_schedules
                     (agency,year,url,sha256,checked,events) VALUES(?,?,?,?,?,?)""",
                     (agency, year, url, digest(raw), checked, canonical(events)))


def refresh_calendar(db, root, *, interval=21600, force=False, download=_download, today=None):
    """Keep independent, atomic last-good schedules, even across a partial outage."""
    today = today or date.today()
    _, templates, ids = _inputs(root)
    checked = utc_now()
    years = [today.year] + ([today.year + 1] if today.month >= 9 else [])
    results = {}
    for agency in ("BEA", "Census", "BLS"):
        with db.connect() as conn:
            last = conn.execute("SELECT attempted FROM calendar_checks WHERE agency=?", (agency,)).fetchone()
        if last and not force and (datetime.now(timezone.utc) - datetime.fromisoformat(last[0])).total_seconds() < interval:
            results[agency] = "recent"
            continue
        cache = {}

        def get(url):
            if url not in cache:
                cache[url] = download(url)
            return cache[url]

        states = []
        for year in years:
            if agency == "BEA":
                sources = [(BEA, bea_rows)]
            elif agency == "Census":
                sources = [(CENSUS, census_rows), (CENSUS.replace(".html", f"-{year}.html"), census_rows)]
            else:
                sources = [(BLS.format(year=year), bls_rows),
                           (FEDERAL.format(year=year), lambda raw: federal_rows(raw, year))]
            for url, parse in sources:
                try:
                    raw = get(url)
                    events = _read_year(parse(raw), agency, year, url, checked, templates, ids)
                except Exception:
                    # A network error, missing optional parser or changed source must not replace a good year.
                    continue
                fallback = url.endswith(".pdf")
                _store(db, "OMB" if fallback else agency, year, url, raw, checked, events)
                states.append("federal fallback" if fallback else "current")
                break
            else:
                states.append("unavailable" if year == today.year else "next year unavailable")
        state = next((s for s in ("unavailable", "next year unavailable", "federal fallback") if s in states), "current")
        with db.connect() as conn:
            conn.execute("INSERT OR REPLACE INTO calendar_checks VALUES(?,?,?)", (agency, checked, state))
        results[agency] = state
    return results


def stored_calendar(db, root):
    base, _, ids = _inputs(root)
    merged = {_key(e): e for e in base["events"]}
    with db.connect() as conn:
        checks = [dict(r) for r in conn.execute("SELECT * FROM calendar_checks ORDER BY agency")]
        schedules = conn.execute("SELECT * FROM calendar_schedules ORDER BY agency='OMB',year").fetchall()
    direct_years = {s["year"] for s in schedules if s["agency"] == "BLS"}
    for schedule in schedules:
        incoming = validate_events(json.loads(schedule["events"]), ids)
        fallback = schedule["agency"] == "OMB"
        # The annual federal plan can predate BLS rescheduling or cancellations.
        if fallback and schedule["year"] in direct_years:
            continue
        if not fallback:
            families = {e["name"] for e in incoming}
            # Remove withdrawn future entries in the covered families only.
            merged = {k: e for k, e in merged.items() if not (
                e["agency"] == schedule["agency"] and e["name"] in families and
                e["date"].startswith(str(schedule["year"])) and e["date"] >= schedule["checked"][:10]
                and e["publication_status"] != "published")}
        for event in incoming:
            key = _key(event)
            previous = merged.get(key)
            if previous and (fallback or previous["publication_status"] == "published"):
                continue
            merged[key] = event
    events = sorted(merged.values(), key=lambda e: (e["date"], e["time"] or "99:99", e["name"]))
    base.update(events=validate_events(events, ids), checks=checks)
    if schedules:
        base["scope"] = f"Selected federal releases through {events[-1]['date']}. Scheduled dates may change."
    return base
