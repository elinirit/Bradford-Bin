import os
from urllib import request

uprn = os.environ["UPRN"]
url = f"https://onlineforms.bradford.gov.uk/ufs/collectiondates.eb?uprn={uprn}"

req = request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
with request.urlopen(req, timeout=30) as resp:
    html = resp.read().decode("utf-8", errors="replace")

print("LUNGHEZZA HTML:", len(html))
print(html[:3000])
