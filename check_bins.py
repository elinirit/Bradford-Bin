import os
import re
from datetime import datetime, timedelta
from urllib import request
from zoneinfo import ZoneInfo
from playwright.sync_api import sync_playwright

URL = "https://onlineforms.bradford.gov.uk/ufs/collectiondates.eb"
postcode = os.environ.get("POSTCODE", "").strip()
house_number = os.environ.get("HOUSE_NUMBER", "").strip()
uprn = os.environ.get("UPRN", "").strip()
ntfy_topic = os.environ["NTFY_TOPIC"].strip()

DATE_RE = re.compile(r"\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+[A-Z][a-z]{2}\s+\d{1,2}\s+\d{4}\b")
CATEGORIES = ("Food Waste", "General waste", "Recycling", "Garden waste")


def send_ntfy(title: str, message: str) -> None:
    req = request.Request(
        f"https://ntfy.sh/{ntfy_topic}",
        data=message.encode("utf-8"),
        headers={"Title": title},
        method="POST",
    )
    with request.urlopen(req, timeout=20) as resp:
        resp.read()


def parse_collections(body_text: str, target_date) -> list[str]:
    lines = [line.strip() for line in body_text.splitlines() if line.strip()]
    current_category = None
    general_dates = set()
    due = []

    for line in lines:
        for cat in CATEGORIES:
            if line.lower() == cat.lower():
                current_category = cat
                break

        for match in DATE_RE.findall(line):
            dt = datetime.strptime(match, "%a %b %d %Y").date()
            if current_category == "General waste":
                general_dates.add(dt)
            if dt == target_date and current_category:
                if current_category not in due:
                    due.append(current_category)

    if target_date in general_dates and "Food Waste" not in due:
        if any("food waste" in l.lower() for l in lines):
            due.append("Food Waste")

    return due


def main() -> None:
    if not postcode:
        raise RuntimeError("Secret POSTCODE mancante o vuoto.")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.set_default_timeout(30000)

        page.goto(URL, wait_until="domcontentloaded")
        page.wait_for_timeout(3000)

        inputs = page.locator("input:visible")
        filled = False
        for i in range(inputs.count()):
            el = inputs.nth(i)
            input_type = (el.get_attribute("type") or "text").lower()
            if input_type in ("text", "search", ""):
                el.fill(postcode)
                filled = True
                break

        if not filled:
            raise RuntimeError("Nessun campo di testo visibile trovato per il postcode.")

        for selector in [
            "input[type='submit']:visible",
            "button[type='submit']:visible",
            "button:has-text('Find'):visible",
            "button:has-text('Search'):visible",
            "button:has-text('Next'):visible",
        ]:
            btn = page.locator(selector).first
            if btn.count() > 0:
                btn.click()
                page.wait_for_timeout(4000)
                break

        needle = (house_number or uprn).strip()
        clicked_address = False

        if page.locator("select:visible").count() > 0:
            sel = page.locator("select:visible").first
            options = sel.locator("option")
            for j in range(options.count()):
                txt = (options.nth(j).inner_text() or "").strip()
                val = options.nth(j).get_attribute("value") or ""
                if needle and txt.lower().startswith(needle.lower() + ","):
                    sel.select_option(val)
                    clicked_address = True
                    break
            if clicked_address:
                page.wait_for_timeout(1500)
                btn = page.locator("input[type='submit']:visible, button[type='submit']:visible").first
                if btn.count() > 0:
                    btn.click()
                    page.wait_for_timeout(4000)

        if not clicked_address and needle:
            addr_link = page.locator("a:visible, button:visible").filter(has_text=f"{needle},").first
            if addr_link.count() > 0:
                addr_link.click()
                page.wait_for_timeout(4000)
                clicked_address = True
            else:
                addr_text = page.locator(f"text=/^{needle},/i").first
                if addr_text.count() > 0:
                    addr_text.click()
                    page.wait_for_timeout(4000)
                    clicked_address = True

        body_text = page.inner_text("body")
        browser.close()

    tz = ZoneInfo("Europe/London")
    now = datetime.now(tz)

    if now.hour >= 12:
        target_date = (now + timedelta(days=1)).date()
        title = "Bidoni Bradford - Domani"
        prefix = "Stasera metti fuori"
        label_when = "domani"
    else:
        target_date = now.date()
        title = "Bidoni Bradford - Oggi!"
        prefix = "Oggi è il giorno di raccolta per"
        label_when = "oggi"

    due = parse_collections(body_text, target_date)

    if due:
        labels = ", ".join(due)
        send_ntfy(
            title,
            f"{prefix}: {labels} ({target_date.isoformat()}).",
        )
        print(f"Notifica inviata per {label_when} ({target_date}): {labels}")
    else:
        print(f"Nessuna raccolta prevista per {label_when} ({target_date}).")


if __name__ == "__main__":
    main()
