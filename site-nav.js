// The shared header wraps differently on phones, tablets and desktops.
// Keep anchor links and the Arena's panel shortcuts clear of all its rows.
const band = document.querySelector(".site-nav-band");
if (band) {
  const measure = () => document.documentElement.style.setProperty("--site-nav-height", band.offsetHeight + "px");
  new ResizeObserver(measure).observe(band);
  measure();
}
