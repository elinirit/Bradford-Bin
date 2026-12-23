import os
import re
from datetime import datetime, timedelta
from urllib import request
from zoneinfo import ZoneInfo
from playwright.sync_api import sync_playwright

URL = "https://onlineforms.bradford.gov.uk/ufs/collectiondates.eb"
uprn = os.environ.get("UPRN", "").strip()
postcode = os.environ.get("POSTCODE", "").strip()
ntfy_topic = os.environ["NTFY_TOPIC"].strip()


def send_ntfy(title: str, message: str) -> None:
    req = request.Request(
        f"https://ntfy.sh/{ntfy_topic}",
        data=message.encode("utf-8"),
        headers={"Title": title},
        method="POST",
    )
    with request.urlopen(req, timeout=20) as resp:
        resp.read()


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.set_default_timeout(30000)

        page.goto(URL, wait_until="domcontentloaded")
        page.wait_for_timeout(3000)

        # Prova a compilare un eventuale campo UPRN o postcode
        inputs = page.locator("input[type='text'], input:not([type='hidden'])")
        count = inputs.count()
        print(f"Campi input trovati: {count}")

        for i in range(count):
            el = inputs.nth(i)
            meta = " ".join([
                el.get_attribute("id") or "",
                el.get_attribute("name") or "",
                el.get_attribute("placeholder") or "",
                el.get_attribute("aria-label") or "",
            ]).lower()
            if uprn and "uprn" in meta:
                el.fill(uprn)
                print(f"Compilato UPRN nel campo {i}")
                break
            if postcode and ("post" in meta or "code" in meta):
                el.fill(postcode)
                print(f"Compilato POSTCODE nel campo {i}")
                break

        # Cerca un pulsante di invio/ricerca
        for selector in [
            "button[type='submit']",
            "input[type='submit']",
            "button:has-text('Search')",
            "button:has-text('Find')",
            "button:has-text('Next')",
            "button:has-text('Continue')",
        ]:
            btn = page.locator(selector).first
            if btn.count() > 0 and btn.is_visible():
                print(f"Click su: {selector}")
                btn.click()
                page.wait_for_timeout(4000)
                break

        body_text = page.inner_text("body")
        print("URL FINALE:", page.url)
        print("=== TESTO PAGINA (primi 2000 car) ===")
        print(body_text[:2000])

        browser.close()

    tomorrow = (datetime.now(ZoneInfo("Europe/London")) + timedelta(days=1)).strftime("%d/%m/%Y")
    text_lower = body_text.lower()
    if tomorrow in body_text and ("green" in text_lower or "grey" in text_lower or "brown" in text_lower):
        found = [c for c in ("green", "grey", "gray", "brown", "food") if c in text_lower]
        send_ntfy(
            "Bidoni Bradford - Domani",
            f"Controlla il turno del {tomorrow} (trovati riferimenti: {', '.join(found)}).",
        )


if __name__ == "__main__":
    main()
