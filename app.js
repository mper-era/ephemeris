for (const [band, list] of Object.entries(HAND))
  for (const x of list.split(";")) {
    const [n, ra, dec] = x.split(",");
    cat.push({ n, ra: +ra, dec: +dec, t: band + " target", band, how: "data", hand: 1 });
  }
const esc = (t) => String(t).replace(/[&<>"]/g, (c) => "&#" + c.charCodeAt(0) + ";");
const $ = (id) => document.getElementById(id),
  r = Math.PI / 180,
  sin = (x) => Math.sin(x * r),
  cos = (x) => Math.cos(x * r),
  mod = (x, m) => ((x % m) + m) % m;
function ecl(l, b, d) {
  const e = 23.439 - 4e-7 * d;
  return {
    ra: mod(Math.atan2(sin(l) * cos(e) - Math.tan(b * r) * sin(e), cos(l)) / r, 360) / 15,
    dec: Math.asin(sin(b) * cos(e) + cos(b) * sin(e) * sin(l)) / r,
  };
}
function sunPos(d) {
  const g = 357.529 + 0.98560028 * d;
  return ecl(280.459 + 0.98564736 * d + 1.915 * sin(g) + 0.02 * sin(2 * g), 0, d);
}
function moonPos(d) {
  const M = 134.963 + 13.064993 * d;
  return ecl(218.316 + 13.176396 * d + 6.289 * sin(M), 5.128 * sin(93.272 + 13.22935 * d), d);
}
function alt(o, d, lat, lon) {
  const p = o.sun ? sunPos(d) : o.moon ? moonPos(d) : o;
  const H = 280.46061837 + 360.98564736629 * d + lon - p.ra * 15;
  let h = Math.asin(sin(lat) * sin(p.dec) + cos(lat) * cos(p.dec) * cos(H)) / r;
  return o.moon ? h - 0.95 * cos(h) : h;
}
const time = (ms) => new Date(ms).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
let limit = 50;
function wiki(o) {
  if (EX[o.n] && EX[o.n].w) return EX[o.n].w;
  const m = o.band == "Optical" && o.n.match(/^M(\d+)\b/);
  const t = m ? "Messier_" + m[1] : WIKI[o.n];
  return t ? "https://en.wikipedia.org/wiki/" + t : null;
}
function pic(o) {
  const f = EX[o.n] && EX[o.n].f;
  return f
    ? `<img class="thumb" src="images/${f}" alt="Sky survey view of ${esc(o.n)}" loading="lazy" width="128" height="128">`
    : "";
}
function links(o) {
  let q = o.n.replace(/\u2212/g, "-");
  if (o.band == "Optical") q = q.split(" ")[0];
  if (o.psr) q = "PSR " + q;
  const a = (u, t) => `<a href="${u}" target="_blank" rel="noopener">${t}</a>`,
    e = encodeURIComponent(q);
  const out = wiki(o) ? [a(wiki(o), "Wikipedia")] : [];
  if (o.sun || o.moon)
    return (
      "<br><small>Position calculated by this site. Flux is a rough typical value. " +
      (out[0] || "") +
      "</small>"
    );
  out.push(a("https://ned.ipac.caltech.edu/byname?objname=" + e, "NED record"));
  if (o.hand)
    return (
      "<br><small>Hand-entered position, not yet checked against a catalog.<br>" +
      out.join(", ") +
      "</small>"
    );
  const [name, url, date] = SRC[o.c];
  const facts = [];
  if (o.s != null) facts.push(`${o.s} Jy at 1.4 GHz`);
  if (o.x) facts.push("spectral slope assumed");
  if (o.m != null) facts.push(`V magnitude ${o.m}`);
  if (o.g != null) facts.push(`energy flux ${o.g.toExponential(2)} erg/cm²/s`);
  return `<small>${facts.length ? facts.join(", ") + ". " : ""}Data from ${a(url, name)}, retrieved ${date}.<br>${out.join(", ")}</small>`;
}
function render() {
  const v = (id) => parseFloat($(id).value),
    lat = v("lat"),
    lon = v("lon"),
    day = Date.parse($("date").value + "T12:00Z");
  const bad =
    [...document.querySelectorAll("input[type=number]")].some(
      (i) =>
        !isFinite(+i.value) ||
        i.value === "" ||
        (!i.checkValidity() && (i.id == "lat" || i.id == "lon")),
    ) || ["D", "eta", "f", "T", "bw", "tau"].some((i) => v(i) <= 0);
  if (bad || isNaN(day)) {
    $("status").textContent = "Fill in every field with a valid value to see the list.";
    $("list").innerHTML = "";
    return;
  }
  const start = day - (lon / 15) * 36e5,
    N = 145,
    ts = [...Array(N)].map((_, i) => start + i * 6e5),
    ds = ts.map((t) => t / 864e5 + 2440587.5 - 2451545);
  const dark = ds.map((d) => alt({ sun: 1 }, d, lat, lon) < -12);
  let out = [];
  for (const o of cat) {
    if (
      ($("band").value &&
        !(
          o.sun || o.moon
            ? ["Radio"]
            : o.c != null && SRC[o.c][0].startsWith("Perley")
              ? ["Radio", "Microwave"]
              : [o.band]
        ).includes($("band").value)) ||
      ($("how").value && o.how != $("how").value)
    )
      continue;
    if (!o.psr && o.s < v("minS")) continue;
    const hs = ds.map((d) => alt(o, d, lat, lon));
    const up = hs.map((h, i) => h >= 20 && (o.how != "optical" || dark[i]));
    if (!up.includes(true)) continue;
    let best = -1;
    hs.forEach((h, i) => {
      if (up[i] && (best < 0 || h > hs[best])) best = i;
    });
    let snr = null;
    if (o.how == "radio") {
      const f = v("f"),
        S = o.sun ? 5e5 : o.moon ? 850 * (f / 1400) ** 2 : o.s * (f / 1400) ** o.a;
      snr =
        ((S * 1e-26 * v("eta") * Math.PI * (v("D") / 2) ** 2) / (2 * 1.380649e-23 * v("T"))) *
        Math.sqrt(v("bw") * 1e6 * v("tau")) *
        (o.psr ? Math.sqrt((1 - (o.w || 0.05)) / (o.w || 0.05)) : 1);
    }
    const ok = o.how == "optical" || snr >= 5;
    if ($("reach").value && !ok) continue;
    out.push({ o, hs, up, best, snr, ok, rank: o.how == "data" ? 0 : ok ? 2 : 1 });
  }
  out.sort((a, b) => b.rank - a.rank || b.hs[b.best] - a.hs[a.best]);
  $("status").textContent = out.length
    ? `${out.length} objects from noon ${$("date").value} to the next noon. Times use this device’s time zone.`
    : "Nothing matches. Try another date or loosen the filters.";
  $("list").innerHTML =
    out
      .slice(0, limit)
      .map(({ o, hs, up, best, snr, ok }) => {
        const xy = (h, i) => `${i},${45 - Math.max(h, -10) / 2}`;
        const method =
          o.how == "data"
            ? o.band == "Infrared"
              ? "Infrared equipment or observatory data"
              : "Observatory data only"
            : o.how == "optical"
              ? "Optical instrument, after dark"
              : ok
                ? "Within reach of your dish"
                : "Beyond your dish";
        const est =
          snr == null
            ? ""
            : `, estimated S/N ${snr >= 100 ? Math.round(snr).toLocaleString() : snr.toPrecision(2)}`;
        return `<div class="row"><div class="info">${pic(o)}<div><h3>${esc(o.n)}</h3><small>${esc(o.t)}</small> · <span class="tag ${o.how}">${method}</span>${est}<br><small>Highest ${Math.round(hs[best])}° at ${time(ts[best])}. Usable for ${(up.filter((x) => x).length / 6).toFixed(1)} h.</small> ${links(o)}</div></div>
<div class="plot"><span class="y" style="top:0">90°</span><span class="y" style="top:73px">20°</span><svg viewBox="0 0 144 50" preserveAspectRatio="none" role="img" aria-label="Altitude from noon to noon">${dark.map((k, i) => (k ? `<rect x="${i}" width="1" height="50" fill="var(--line)" opacity=".45"/>` : "")).join("")}<path d="M0 35H144" stroke="var(--mute)" stroke-dasharray="2 3" fill="none"/><polyline points="${hs.map(xy).join(" ")}" fill="none" stroke="var(--${o.how == "optical" ? "opt" : o.how})" stroke-width="2" vector-effect="non-scaling-stroke"/></svg><div class="x">${[0, 36, 72, 108, 144].map((i) => `<span>${new Date(ts[i]).toLocaleTimeString([], { hour: "numeric" })}</span>`).join("")}</div></div></div>`;
      })
      .join("") +
    (out.length > limit
      ? '<button type="button" onclick="limit+=50;render()">Show More</button>'
      : "");
}
const n = new Date();
$("date").value = new Date(n - n.getTimezoneOffset() * 6e4).toISOString().slice(0, 10);
const keep = ["lat", "lon", "D", "eta", "f", "T", "bw", "tau", "minS"];
try {
  const s = JSON.parse(localStorage.getItem("overhead") || "{}");
  keep.forEach((k) => {
    if (s[k] != null) $(k).value = s[k];
  });
} catch (e) {}
document.querySelectorAll("input,select").forEach(
  (el) =>
    (el.onchange = () => {
      try {
        localStorage.setItem(
          "overhead",
          JSON.stringify(Object.fromEntries(keep.map((k) => [k, $(k).value]))),
        );
      } catch (e) {}
      render();
    }),
);
$("geo").onclick = () => {
  const fail = () =>
    ($("status").textContent =
      "Location is unavailable here. Type your latitude and longitude instead.");
  if (!navigator.geolocation) return fail();
  navigator.geolocation.getCurrentPosition((p) => {
    $("lat").value = p.coords.latitude.toFixed(2);
    $("lon").value = p.coords.longitude.toFixed(2);
    $("lat").onchange();
  }, fail);
};
render();
function spy() {
  let id = "planner";
  for (const i of ["method", "graphs"])
    if ($(i).getBoundingClientRect().top < innerHeight / 3) id = i;
  if (innerHeight + scrollY >= document.body.scrollHeight - 2) id = "graphs";
  document
    .querySelectorAll('aside a[href^="#"]')
    .forEach((a) => a.classList.toggle("on", a.hash == "#" + id));
}
addEventListener("scroll", spy, { passive: true });
spy();