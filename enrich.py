# Pull images for each object from wikimedia commons and put information into extras.json

import argparse, csv, hashlib, json, re, time, zipfile
from pathlib import Path
import requests

HAND = [["Betelgeuse", 5.919, 7.41], ["Antares", 16.49, -26.43], ["Mira", 2.322, -2.98], ["IRC+10216", 9.799, 13.28], ["VY Canis Majoris", 7.383, -25.77], ["Eta Carinae", 10.751, -59.68], ["M82", 9.931, 69.68], ["NGC 253", 0.793, -25.29], ["Arp 220", 15.583, 23.5], ["Spica", 13.42, -11.16], ["Bellatrix", 5.419, 6.35], ["Regulus", 10.14, 11.97], ["Alnilam", 5.604, -1.2], ["Zeta Puppis", 8.06, -40.0], ["Achernar", 1.629, -57.24], ["Sirius B", 6.752, -16.72], ["HZ 43", 13.273, 29.1], ["3C 273", 12.485, 2.05], ["Scorpius X-1", 16.333, -15.64], ["Cygnus X-1", 19.973, 35.2], ["Cygnus X-3", 20.541, 40.96], ["Hercules X-1", 16.964, 35.34], ["Vela X-1", 9.035, -40.55], ["GRS 1915+105", 19.253, 10.95], ["Crab Nebula", 5.575, 22.01], ["Cassiopeia A", 23.39, 58.81], ["Perseus Cluster", 3.33, 41.51]]
CONTACT = "maperera.school@gmail.com"
SIZE = 512
http = requests.Session()
http.headers["User-Agent"] = f"Overhead-sky-planner/0.1 ({CONTACT or 'personal project'})"

def get(url, **kwargs):
    # GET that waits and retries when the server says to slow down
    for attempt in range(6):
        r = http.get(url, timeout=60, **kwargs)
        if r.status_code not in (429, 503):
            break
        header = r.headers.get("Retry-After", "")
        wait = int(header) if header.isdigit() else 10 * 2 ** attempt
        print(f"  server busy, waiting {wait} s")
        time.sleep(wait)
    r.raise_for_status()
    return r

def titles(name):
    # Likely article titles, best first
    first = name.split()[0]
    if m := re.match(r"M(\d+)$", first):
        return [f"Messier {m[1]}"]
    if m := re.match(r"(NGC|IC)0*(\d+)$", first):
        return [f"{m[1]} {m[2]}"]
    if re.match(r"[BJ]\d{4}[+\-]", name):
        return ["PSR " + name]
    return [name]

def resolve(wanted):
    # Map each requested title to a real article URL
    cache = Path("wiki_cache.json")
    found = json.loads(cache.read_text()) if cache.exists() else {}
    wanted = [t for t in wanted if t not in found]
    for i in range(0, len(wanted), 50):
        batch = wanted[i:i + 50]
        r = get("https://en.wikipedia.org/w/api.php", params={
            "action": "query", "format": "json", "formatversion": 2, "redirects": 1,
            "prop": "pageprops|info", "inprop": "url", "titles": "|".join(batch)})
        q = r.json()["query"]
        step = {x["from"]: x["to"] for x in q.get("normalized", [])}
        redirect = {x["from"]: x["to"] for x in q.get("redirects", [])}
        pages = {p["title"]: p for p in q["pages"]}
        for t in batch:
            final = step.get(t, t)
            final = redirect.get(final, final)
            p = pages.get(final)
            if p and not p.get("missing") and not final.startswith("List of") \
                    and "disambiguation" not in p.get("pageprops", {}):
                found[t] = p["fullurl"]
            else:
                found[t] = None
        cache.write_text(json.dumps(found))
        print(f"  Wikipedia: {min(i + 50, len(wanted))}/{len(wanted)}")
        time.sleep(3)
    return found

def sizes():
    # Object sizes in arcminutes from the OpenNGC files build_catalog.py saved
    found = {}
    for filename in ("NGC.csv", "addendum.csv"):
        path = Path("raw") / filename
        if not path.exists():
            print(f"  {path} not found: using the default view size")
            continue
        with path.open(encoding="utf-8") as f:
            for row in csv.DictReader(f, delimiter=";"):
                if row.get("MajAx"):
                    key = f"M{int(row['M'])}" if row.get("M") else row["Name"]
                    found[key] = float(row["MajAx"])
    return found

def image(ra_hours, dec, fov):
    error = "response was not a JPEG"
    for host in ("alasky", "alaskybis"):
        try:
            r = get(f"https://{host}.cds.unistra.fr/hips-image-services/hips2fits",
                    params={"hips": "CDS/P/DSS2/color", "ra": ra_hours * 15, "dec": dec,
                            "fov": fov, "width": SIZE, "height": SIZE,
                            "projection": "TAN", "format": "jpg"})
            if r.content[:2] == b"\xff\xd8":
                return r.content
        except requests.RequestException as exc:
            error = exc
    print("  no image:", error)

def filename(name):
    #Readable and unique, even for names differing only in punctuation
    safe = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")[:50]
    return f"{safe}_{hashlib.md5(name.encode()).hexdigest()[:6]}.jpg"

def zip_parts(files, limit=20_000_000):
    part, used, archive = 0, limit, None
    for path in files:
        if used + path.stat().st_size > limit:
            if archive:
                archive.close()
            part, used = part + 1, 0
            archive = zipfile.ZipFile(f"images_part{part}.zip", "w", zipfile.ZIP_STORED)
        archive.write(path, path.name)
        used += path.stat().st_size
    if archive:
        archive.close()
    print(f"Wrote {part} zip file(s): images_part1.zip onward")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, help="only do the first N, to test size")
    args = parser.parse_args()
    objects = [(e["name"], e["ra"], e["dec"]) for e in json.loads(Path("catalog.json").read_text())]
    objects += [tuple(h) for h in HAND]
    unique = {}
    for name, ra, dec in objects:
        unique.setdefault(name, (ra, dec))
    names = list(unique)[:args.limit]

    out = Path("extras.json")
    extras = json.loads(out.read_text()) if out.exists() else {}
    pages = resolve(sorted({t for n in names if not n.startswith(("NVSS ", "4FGL "))
                            for t in titles(n)}))
    folder = Path("images")
    folder.mkdir(exist_ok=True)
    major, done = sizes(), []
    for k, name in enumerate(names, 1):
        item = extras.setdefault(name, {})
        item.pop("i", None)  # drop the old small thumbnail
        link = next((pages[t] for t in titles(name) if pages.get(t)), None)
        if link:
            item["w"] = link
        path = folder / filename(name)
        if not path.exists():
            arcmin = major.get(name.split()[0])
            fov = min(max(1.5 * arcmin / 60, 0.1), 4) if arcmin else 0.25
            if data := image(*unique[name], fov):
                path.write_bytes(data)
            time.sleep(0.2)
        if path.exists():
            item["f"] = path.name
            done.append(path)
        if k % 50 == 0 or k == len(names):
            out.write_text(json.dumps(extras))
            print(f"{k}/{len(names)}")

    total = sum(p.stat().st_size for p in done)
    print(f"{len(done)} images, {total / 1e6:.1f} MB, average {total / max(len(done), 1) / 1000:.0f} KB")
    if not args.limit:
        zip_parts(done)

if __name__ == "__main__":
    main()