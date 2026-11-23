VisionGuard design: Ubuntu console + phone, Free/Pro plans and licenses
=======================================================================

Main.dc.html                  Review board: switch between "Ubuntu console" (Admin and IT side by side)
                              and "Phone". Plan and License switches at the top drive both.
                              Pan with two fingers or by dragging the grey area; pinch or Ctrl + scroll to zoom;
                              double-click the grey area to fit.
VisionGuard-Console.dc.html   The console component (1440 x 900).
VisionGuard-Phone.dc.html     The phone component with its own review panel (role, language, theme,
                              orientation). Screen 360 x 780 with the front camera in the display.
canvas.json                   Board layout of the design canvas.
support.js                    Runtime the .dc.html files load.
assets/visionguard.png        App icon.
assets/pay/mastercard.svg     Official Mastercard symbol (also built into both pages).

To open locally, serve this folder with any static web server, for example:
  python3 -m http.server 8000
then open http://localhost:8000/Main.dc.html
(Opening the file directly from disk does not load the components.)

Activation keys to try: VG07-PRO0-7K2Q-9MXD upgrades to Pro, VG07-RNEW-2028-Q4ZT renews.
Prices shown are placeholders (EGP 2,500 a month, EGP 25,000 a year, before 14% VAT).
