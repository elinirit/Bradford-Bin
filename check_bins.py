import os
from datetime import datetime, timedelta
from urllib import request
from zoneinfo import ZoneInfo
from playwright.sync_api import sync_playwright

URL = "https://onlineforms.bradford.gov.uk/ufs/collectiondates.eb"
postcode = os.environ.get("POSTCODE", "").strip()
house_number = os.environ.get("HOUSE_NUMBER", "").strip()
uprn = os.environ.get("UPRN", "").strip()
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
    if not postcode:
        raise RuntimeError("Secret POSTCODE mancante o vuoto.")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.set_default_timeout(30000)

        page.goto(URL, wait_until="domcontentloaded")
        page.wait_for_timeout(3000)

        # Compila il primo campo di testo visibile con il postcode
        filled = False
        inputs = page.locator("input:visible")
        for i in range(inputs.count()):
            el = inputs.nth(i)
            input_type = (el.get_attribute("type") or "text").lower()
            if input_type in ("text", "search", ""):
                el.fill(postcode)
                print(f"Inserito POSTCODE nel campo visibile {i}")
                filled = True
                break

        if not filled:
            raise RuntimeError("Nessun campo di testo visibile trovato per il postcode.")

        # Clicca il pulsante di ricerca/invio
        for selector in [
            "input[type='submit']:visible",
            "button[type='submit']:visible",
            "button:has-text('Find'):visible",
            "button:has-text('Search'):visible",
            "button:has-text('Next'):visible",
        ]:
            btn = page.locator(selector).first
            if btn.count() > 0:
                print(f"Click su: {selector}")
                btn.click()
                page.wait_for_timeout(4000)
                break

                # Seleziona il tuo indirizzo dall'elenco (sia come link/testo sia come <select>)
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
                    print(f"Selezionato da select: {txt}")
                    clicked_address = True
                    break
            if clicked_address:
                page.wait_for_timeout(1500)
                btn = page.locator("input[type='submit']:visible, button[type='submit']:visible").first
                if btn.count() > 0:
                    btn.click()
                    page.wait_for_timeout(4000)

        if not clicked_address and needle:
            # Cerca la riga dell'indirizzo che inizia con il numero civico (es. "101,")
            addr_link = page.locator("a:visible, button:visible").filter(has_text=f"{needle},").first
            if addr_link.count() > 0:
                print(f"Click su indirizzo: {addr_link.inner_text().strip()}")
                addr_link.click()
                page.wait_for_timeout(4000)
                clicked_address = True
            else:
                addr_text = page.locator(f"text=/^{needle},/i").first
                if addr_text.count() > 0:
                    print(f"Click su testo indirizzo: {addr_text.inner_text().strip()}")
                    addr_text.click()
                    page.wait_for_timeout(4000)
                    clicked_address = True

        body_text = page.inner_text("body")
        print("URL FINALE:", page.url)
        print("=== TESTO PAGINA (primi 2000 car) ===")
        print(body_text[:2000])
        browser.close()

    tomorrow = (datetime.now(ZoneInfo("Europe/London")) + timedelta(days=1)).strftime("%d/%m/%Y")
    text_lower = body_text.lower()
    found = [c for c in ("green", "grey", "gray", "brown", "food") if c in text_lower]

    if tomorrow in body_text and found:
        send_ntfy(
            "Bidoni Bradford - Domani",
            f"Controlla il turno del {tomorrow} (trovati riferimenti: {', '.join(found)}).",
        )
        print(f"Notifica inviata per {tomorrow}: {found}")
    else:
        print(f"Nessun match per domani ({tomorrow}). Colori trovati: {found}")


if __name__ == "__main__":
    main()
