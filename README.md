# קניון הנהר / Canyon River

A 3D arcade flying game in the browser: https://canyon.tsemach.dev

Fly a jet up a river between canyon walls, pick a side at each fork, blow up the bridges and don't run out of fuel. An original game, with its own models, map and code, in the spirit of early-eighties vertical river shooters. Hebrew and English, phone and computer.

## Controls

| | Steer | Speed | Fire |
| --- | --- | --- | --- |
| Phone, tilt | Tilt left / right | Tilt forward / back | Hold the red FIRE button (or tap the river) |
| Phone, finger | Drag; the jet follows | Drag up / down | Hold the red FIRE button |
| Keyboard | ← → or A D | ↑ ↓ or W S | Space |

On a phone, the AUTO switch above the FIRE button fires by itself. Auto-fire spares the fuel tanks; the button and the space bar don't.

## Run

No build step. Everything is in `public/index.html`; three.js 0.170 loads from a CDN.

```bash
python3 -m http.server 8080 -d public
```

Opening `/#test` stops the game loop and exposes `window.T`, for stepping the game from a headless browser.

## Deploy (Cloudflare Pages)

```bash
CLOUDFLARE_ACCOUNT_ID=39119b45dc8ef2a6943ac33a99def6a0 npx -y wrangler@3 pages deploy public --project-name=canyon-river --branch=main
```
