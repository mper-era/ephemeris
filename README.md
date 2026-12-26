# Ephemeris

A free multiwavelength sky planner: what is above you, and what can you observe?

Live site: https://ephemeris-planner.vercel.app/

The site is plain HTML, CSS, and JavaScript with no build step.

## Features

- Lists objects that rise at least 20° above your horizon, from local noon to the next noon
- Filters by wavelength band, observing method and minimum radio flux
- Estimates radio signal-to-noise for your dish and receiver
- Shows an altitude graph, sky image and reference links for each object
- Includes Sun and Moon calculations

## How it Works

Altitude $h$ comes from latitude $\phi$, declination $\delta$ and hour angle $H = \text{LST} - \alpha$:

$$\sin h = \sin\phi\,\sin\delta + \cos\phi\,\cos\delta\,\cos H$$

For a steady, unresolved source much weaker than the system noise:

$$\text{S/N} \approx \frac{S A_{\text{eff}}}{2k\,T_{\text{sys}}}\sqrt{\Delta\nu\,\tau}$$

Pulsar estimates add a duty-cycle factor. A source counts as reachable at signal-noise ratios above 5.

## Project Layout

| Path | Purpose |
|---|---|
| `index.html`, `style.css` | Page and styling |
| `app.js` | Logic and the embedded catalog |
| `images/` | Sky survey thumbnails |
| `buildcatalog.py` | Downloads and filters the catalogs into `catalog.json` |
| `enrich.py` | Finds Wikipedia links and downloads images, writing `extras.json` |
| `raw/` | Downloaded source files |

## Rebuilding the Data

```bash
pip install psrqpy astroquery astropy numpy requests
python3 buildcatalog.py
python3 enrich.py
```

Set `CONTACT` in `enrich.py` first, as Wikimedia asks scripts to identify themselves. The site does not read `catalog.json` or `extras.json` directly, so new data must also be copied into `app.js`.

## Data Sources

- [ATNF Pulsar Catalogue](https://www.atnf.csiro.au/research/pulsar/psrcat/)
- [Perley & Butler 2017](https://vizier.cfa.harvard.edu/viz-bin/VizieR?-source=J/ApJS/230/7)
- [NVSS](https://vizier.cfa.harvard.edu/viz-bin/VizieR?-source=VIII/65)
- [Fermi 4FGL-DR4](https://fermi.gsfc.nasa.gov/ssc/data/access/lat/14yr_catalog/)
- [OpenNGC](https://github.com/mattiaverga/OpenNGC), licensed CC BY-SA 4.0
- Images: Digitized Sky Survey (DSS2) via CDS hips2fits

## Limitations

- Positions are approximate and ignore precession, check them against Stellarium or another software before a session.
- Fluxes vary with time, and one object can appear once per catalog.
- S/N estimates are first-order and usually optimistic as a result.
