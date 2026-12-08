#!/usr/bin/env python3
"""google_ads_patch.py - install Google Ads conversion tracking across the Radiant Rides site.

Account 319-098-6792 (Dylan's, linked to the Sutera MCC), tag AW-18621863399, added
2026-12-08 for the two week Google Ads trial on the $990 interior and exterior ceramic
offer (/interior-exterior-ceramic).

Two pieces on every page, both anchored on the GA4 block so tracking stays in one cluster:

  1. `gtag('config', 'AW-18621863399');` straight after the GA4 config call. gtag.js is
     already loaded for GA4, so this adds no request; it turns on the Ads conversion
     linker (stores the gclid first-party) on every page, not only the ad landing page.

  2. A script marked SUTERA_GOOGLE_ADS, placed after the Meta pixel (or after GA4 when a
     page has no pixel), that
       - fires `Quote form - website` on /thank-you. The Formspree `_next` field lands
         there only after Formspree ACCEPTED the submission, the same reason the Meta
         Lead event lives there;
       - fires `Click to call - website` on any tel: tap;
       - remembers the ad click (gclid / gbraid / wbraid) for the tab and stamps it into
         every Formspree form as hidden `source=google-ads` + `gclid` fields, so a paid
         lead is identifiable in the email and in the Formspree lead logs.

Conversion actions are created by Google Ads Optimizer/scripts/radiant_conversions.py.
Both count ONE per click, so a refreshed thank-you page or a second tap is not a second lead.

_build_suburb_lps.py finish() runs this after the Meta pixel patcher, so a regenerated
page cannot ship without it.

Idempotent. Safe to re-run. Usage: python3 .build/google_ads_patch.py
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

AW_ID = "AW-18621863399"
FORM_LABEL = "AW-18621863399/tjKWCIHg3scdEOerzK9F"   # Quote form - website
CALL_LABEL = "AW-18621863399/6j92CITg3scdEOerzK9F"   # Click to call - website

GA4_CONFIG = "gtag('config', 'G-C62DXBY0EC');"
AW_CONFIG = "gtag('config', '%s');" % AW_ID
MARKER = "SUTERA_GOOGLE_ADS"
PIXEL_END = "<!-- End Meta Pixel Code -->"
# 404.html carries no GA4 block (and no pixel); nothing on it can convert.
EXCLUDE = {"404.html"}

SNIPPET = """
<!-- Google Ads conversions + click attribution -->
<script>/* %(marker)s */
(function(){
  function conv(label){ if (typeof window.gtag === 'function') { window.gtag('event', 'conversion', {send_to: label, transport_type: 'beacon'}); } }
  if (location.pathname.replace(/\\/$/, '').replace(/\\.html$/, '') === '/thank-you') conv('%(form)s');
  document.addEventListener('click', function(e){
    var a = e.target.closest ? e.target.closest('a[href^="tel:"]') : null;
    if (a) conv('%(call)s');
  }, true);
  var KEY = 'rrac_attr', attr = null;
  try { attr = JSON.parse(sessionStorage.getItem(KEY) || 'null'); } catch (e) {}
  var p = new URLSearchParams(location.search);
  var id = p.get('gclid') || p.get('gbraid') || p.get('wbraid') || '';
  if (id || (!attr && p.get('utm_source'))) {
    attr = {source: id ? 'google-ads' : p.get('utm_source'), gclid: id, landing_page: location.pathname};
    try { sessionStorage.setItem(KEY, JSON.stringify(attr)); } catch (e) {}
  }
  if (!attr) return;
  function stamp(){
    document.querySelectorAll('form[action*="formspree"]').forEach(function(f){
      Object.keys(attr).forEach(function(k){
        if (!attr[k] || f.querySelector('input[name="' + k + '"]')) return;
        var i = document.createElement('input');
        i.type = 'hidden'; i.name = k; i.value = attr[k];
        f.appendChild(i);
      });
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', stamp); else stamp();
})();
</script>
""" % {"marker": MARKER, "form": FORM_LABEL, "call": CALL_LABEL}


def patch(path):
    """Return (changed, note) after injecting whatever this page is missing."""
    with open(path, encoding="utf-8") as fh:
        html = fh.read()
    original = html
    notes = []

    if GA4_CONFIG not in html:
        return False, "SKIPPED - no GA4 config block to anchor to"

    if AW_CONFIG not in html:
        html = html.replace(GA4_CONFIG, GA4_CONFIG + "\n  " + AW_CONFIG, 1)
        notes.append("Ads config")

    if MARKER not in html:
        end = html.find(PIXEL_END)
        if end != -1:
            cut = end + len(PIXEL_END)
        else:
            idx = html.find(AW_CONFIG)
            close = html.find("</script>", idx)
            if close == -1:
                return False, "SKIPPED - unterminated GA4 script block"
            cut = close + len("</script>")
        html = html[:cut] + SNIPPET + html[cut:]
        notes.append("conversions + attribution")

    if html == original:
        return False, "already installed"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    return True, " + ".join(notes)


def main():
    pages = sorted(f for f in os.listdir(ROOT) if f.endswith(".html") and f not in EXCLUDE)
    if not pages:
        sys.exit("no HTML pages found in %s" % ROOT)
    changed = skipped = 0
    for name in pages:
        did, note = patch(os.path.join(ROOT, name))
        changed += did
        skipped += note.startswith("SKIPPED")
        print("%-40s %s" % (name, note))
    print("\n%d page(s) patched, %d unchanged, %d skipped." %
          (changed, len(pages) - changed - skipped, skipped))
    if skipped:
        sys.exit(1)


if __name__ == "__main__":
    main()
