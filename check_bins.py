import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from urllib import request
from zoneinfo import ZoneInfo

COUNCIL = "BradfordMDC"
URL = "https://onlineforms.bradford.gov.uk/ufs/collectiondates.eb"

postcode = os.environ["POSTCODE"]
number = os.environ["HOUSE_NUMBER"]
ntfy_topic = os.environ["NTFY_TOPIC"]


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
    cmd = [
        sys.executable,
        "-m",
        "uk_bin_collection.uk_bin_collection.collect_data",
        COUNCIL,
        URL,
        "-p", postcode,
        "-n", number,
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=90, check=True)
        data = json.loads(result.stdout)
    except subprocess.CalledProcessError as e:
        print("=== STDOUT ===")
        print(e.stdout)
        print("=== STDERR ===")
        print(e.stderr)
        send_ntfy(
            "Errore Bidoni Bradford",
            "Non sono riuscito a leggere le date dal sito del council. Controlla manualmente.",
        )
        sys.exit(1)
    except Exception as e:
        print(f"Errore generico: {e}", file=sys.stderr)
        send_ntfy(
            "Errore Bidoni Bradford",
            "Non sono riuscito a leggere le date dal sito del council. Controlla manualmente.",
        )
        sys.exit(1)

    tomorrow = (datetime.now(ZoneInfo("Europe/London")) + timedelta(days=1)).strftime("%Y-%m-%d")
    bins = data.get("bins", [])
    due_tomorrow = []

    for b in bins:
        raw_date = str(b.get("collectionDate") or b.get("date") or "")
        if "/" in raw_date:
            dd, mm, yyyy = raw_date.split("/")[:3]
            norm_date = f"{yyyy}-{mm.zfill(2)}-{dd.zfill(2)}"
        else:
            norm_date = raw_date[:10]

        if norm_date == tomorrow:
            due_tomorrow.append(b.get("type", "Bidone"))

    if due_tomorrow:
        labels = ", ".join(due_tomorrow)
        send_ntfy(
            "Bidoni Bradford - Domani",
            f"Stasera metti fuori: {labels} (raccolta del {tomorrow}).",
        )
        print(f"Notifica inviata per: {labels}")
    else:
        print(f"Nessuna raccolta prevista per domani ({tomorrow}).")


if __name__ == "__main__":
    main()
