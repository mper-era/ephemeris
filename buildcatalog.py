# Create catalog.json and pull from databases

import argparse, csv, datetime, io, json, math, sys # needs psrqpy astroquery astropy numpy requests
from pathlib import Path

import requests

RAW = Path("raw")
TODAY = datetime.date.today().isoformat()

PERLEY_URL = "https://vizier.cfa.harvard.edu/viz-bin/VizieR?-source=J/ApJS/230/7"
VIZIER_SERVERS = ("vizier.cfa.harvard.edu", "vizier.cds.unistra.fr", "vizier.nao.ac.jp")
NGC_URL = "https://raw.githubusercontent.com/mattiaverga/OpenNGC/master/database_files/"
FERMI_URL = "https://fermi.gsfc.nasa.gov/ssc/data/access/lat/14yr_catalog/gll_psc_v35.fit"

# (name and J2000 designation, VizieR column), J designation gives the position to about 1 arcmin
PERLEY_SOURCES = [
    ("J0133-3629", "J0133"), ("3C48 J0137+3309", "3C48"), ("Fornax A J0322-3712", "ForA"),
    ("3C123 J0437+2940", "3C123"), ("J0444-2809", "J0444"), ("3C138 J0521+1638", "3C138"),
    ("Pictor A J0519-4546", "PicA"), ("Taurus A J0534+2200", "3C144"),
    ("3C147 J0542+4951", "3C147"), ("3C196 J0813+4813", "3C196"),
    ("Hydra A J0918-1205", "3C218"), ("Virgo A J1230+1223", "3C274"),
    ("3C286 J1331+3030", "3C286"), ("3C295 J1411+5212", "3C295"),
    ("Hercules A J1651+0459", "3C348"), ("3C353 J1720-0058", "3C353"),
    ("3C380 J1829+4844", "3C380"), ("Cygnus A J1959+4044", "3C405"),
    ("3C444 J2214-1701", "3C444"), ("Cassiopeia A J2323+5848", "3C461"),
]


def entry(name, ra_deg, dec_deg, kind, band, how, source, url, **extra):
    # One row of the website catalog, RA is stored in hours
    return dict(name=name, ra=round(float(ra_deg) / 15, 5), dec=round(float(dec_deg), 4),
                type=kind, band=band, how=how, source=source, source_url=url,
                retrieved=TODAY, **extra)


def download(url, filename):
    r = requests.get(url, timeout=180)
    r.raise_for_status()
    path = RAW / filename
    path.write_bytes(r.content)
    return path


def vizier_table(catalog, **options):
    # Query VizieR, trying each mirror
    from astroquery.vizier import Vizier
    errors = []
    for server in VIZIER_SERVERS:
        try:
            tables = Vizier(vizier_server=server, row_limit=-1, **options).get_catalogs(catalog)
            if len(tables):
                return tables[0]
            errors.append(f"{server}: no table returned")
        except Exception as exc:
            errors.append(f"{server}: {exc}")
    raise RuntimeError("; ".join(errors))


def perley(args):
    table = vizier_table("J/ApJS/230/7/table5", columns=["**"])
    table.write(RAW / "perley_table5.csv", format="ascii.csv", overwrite=True)
    columns = {c.lstrip("_"): c for c in table.colnames}
    out = []
    for label, column in PERLEY_SOURCES:
        points = []
        for freq, flux in zip(table[columns["Freq"]], table[columns[column]]):
            freq, flux = float(freq), float(flux)  # blank cells become NaN
            if flux > 0:  # zero means not observed
                points.append((freq, flux))
        points.sort()
        below = [p for p in points if p[0] <= 1.4]
        above = [p for p in points if p[0] > 1.4]
        if not below or not above:
            continue
        (f1, s1), (f2, s2) = below[-1], above[0]
        alpha = math.log(s2 / s1) / math.log(f2 / f1)
        name, jname = label.rsplit(" ", 1) if " " in label else (label, label)
        sign = "+" if "+" in jname else "-"
        hm, dm = jname[1:].split(sign)
        ra = 15 * (int(hm[:2]) + int(hm[2:]) / 60)
        dec = (int(dm[:2]) + int(dm[2:]) / 60) * (1 if sign == "+" else -1)
        out.append(entry(name, ra, dec, "Radio calibrator", "Radio", "radio",
                         "Perley & Butler 2017", PERLEY_URL, freq_mhz=1400,
                         flux_jy=round(s1 * (1.4 / f1) ** alpha, 3), alpha=round(alpha, 2)))
    return out


def atnf(args):
    from psrqpy import QueryATNF
    query = QueryATNF(params=["PSRJ", "PSRB", "RAJD", "DECJD", "S1400", "P0", "W50"])
    table = query.pandas
    table.to_csv(RAW / "atnf.csv", index=False)
    table = table.dropna(subset=["RAJD", "DECJD", "S1400"])
    out = []
    for _, row in table.nlargest(args.pulsars, "S1400").iterrows():
        name = row["PSRB"] if isinstance(row["PSRB"], str) else row["PSRJ"]
        duty = row["W50"] / (row["P0"] * 1000)  # W50 is in ms, P0 in s
        out.append(entry(name, row["RAJD"], row["DECJD"], "Pulsar", "Radio", "radio",
                         f"ATNF Pulsar Catalogue v{query.get_version}",
                         "https://www.atnf.csiro.au/research/pulsar/psrcat/",
                         freq_mhz=1400, flux_jy=round(row["S1400"] / 1000, 5),
                         alpha=-1.6, alpha_assumed=True, pulsar=True,
                         duty=round(float(duty), 4) if 0 < duty < 1 else None))
    return out


def nvss(args):
    table = vizier_table("VIII/65/nvss",
                         columns=["_RAJ2000", "_DEJ2000", "NVSS", "S1.4"],
                         column_filters={"S1.4": f">{args.nvss_min_jy * 1000}"})
    table.write(RAW / "nvss_bright.csv", format="ascii.csv", overwrite=True)
    return [entry(f"NVSS J{row['NVSS']}", row["_RAJ2000"], row["_DEJ2000"],
                  "Radio source", "Radio", "radio", "NVSS (VizieR VIII/65)",
                  "https://vizier.cds.unistra.fr/viz-bin/VizieR?-source=VIII/65",
                  freq_mhz=1400, flux_jy=round(float(row["S1.4"]) / 1000, 3),
                  alpha=-0.7, alpha_assumed=True)
            for row in table]


def sexagesimal(text):
    sign = -1 if text.startswith("-") else 1
    d, m, s = (abs(float(x)) for x in text.split(":"))
    return sign * (d + m / 60 + s / 3600)


def openngc(args):
    rows = []
    for filename in ("NGC.csv", "addendum.csv"):
        text = download(NGC_URL + filename, filename).read_text(encoding="utf-8")
        rows += list(csv.DictReader(io.StringIO(text), delimiter=";"))
    out, seen = [], set()
    for row in rows:
        if row["Type"] in ("Dup", "NonEx") or not row["RA"] or not row["Dec"]:
            continue
        mag = float(row["V-Mag"]) if row.get("V-Mag") else None
        messier = f"M{int(row['M'])}" if row.get("M") else None
        if not messier and (mag is None or mag > args.max_mag):
            continue
        common = (row.get("Common names") or "").split(",")[0]
        name = f"{messier or row['Name']} {common}".strip()
        if (messier or name) in seen:
            continue
        seen.add(messier or name)
        out.append(entry(name, sexagesimal(row["RA"]) * 15, sexagesimal(row["Dec"]),
                         row["Type"], "Optical", "optical", "OpenNGC (CC BY-SA 4.0)",
                         "https://github.com/mattiaverga/OpenNGC", mag=mag))
    return out


def fermi(args):
    from astropy.io import fits
    path = download(FERMI_URL, "gll_psc_v35.fit")
    with fits.open(path) as hdul:
        data = hdul["LAT_Point_Source_Catalog"].data
        good = [r for r in data if r["Flags"] == 0 and math.isfinite(r["Energy_Flux100"])]
        good.sort(key=lambda r: r["Energy_Flux100"], reverse=True)
        return [entry(r["ASSOC1"].strip() or r["Source_Name"].strip(),
                      r["RAJ2000"], r["DEJ2000"],
                      r["CLASS1"].strip() or "Unassociated", "Gamma-ray", "data",
                      "Fermi 4FGL-DR4", FERMI_URL, id=r["Source_Name"].strip(),
                      energy_flux=float(f"{r['Energy_Flux100']:.3g}"))
                for r in good[:args.gamma]]


def separation(a, b):
    # Angle between two entries in degrees
    d1, d2 = math.radians(a["dec"]), math.radians(b["dec"])
    dra = math.radians((a["ra"] - b["ra"]) * 15)
    c = math.sin(d1) * math.sin(d2) + math.cos(d1) * math.cos(d2) * math.cos(dra)
    return math.degrees(math.acos(max(-1, min(1, c))))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pulsars", type=int, default=100)
    p.add_argument("--gamma", type=int, default=100)
    p.add_argument("--nvss-min-jy", type=float, default=2.0)
    p.add_argument("--max-mag", type=float, default=9.0, help="faintest non-Messier object")
    p.add_argument("--allow-partial", action="store_true", help="write even if a source fails")
    args = p.parse_args()
    RAW.mkdir(exist_ok=True)

    results, failed = {}, []
    for fn in (perley, atnf, nvss, openngc, fermi):
        try:
            results[fn.__name__] = fn(args)
            if not results[fn.__name__]:
                raise ValueError("no rows returned")
            print(f"{fn.__name__:8} {len(results[fn.__name__])} objects")
        except Exception as exc:
            failed.append(fn.__name__)
            print(f"{fn.__name__:8} FAILED: {exc}", file=sys.stderr)

    if failed and not args.allow_partial:
        sys.exit("catalog.json not written. Fix the failures or use --allow-partial.")

    # NVSS splits big sources into pieces, drop anything near a calibrator
    calibrators = results.get("perley", [])
    if "nvss" in results:
        results["nvss"] = [n for n in results["nvss"]
                           if all(separation(n, c) > 0.5 for c in calibrators)]

    catalog = [e for rows in results.values() for e in rows]
    Path("catalog.json").write_text(json.dumps(catalog, indent=1, allow_nan=False))
    print(f"Wrote {len(catalog)} objects to catalog.json")


if __name__ == "__main__":
    main()