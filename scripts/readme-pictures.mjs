// Makes the header picture of the README: docs/assets/header.png.
// The integration has no screens of its own, so the header is a drawing of what it does: the AC unit and
// Home Assistant talk through the IntesisHome cloud, and the three words are what the reader gets.
// By hand: node scripts/readme-pictures.mjs
// Playwright from a global install; PLAYWRIGHT=<path to its index.mjs> to use another,
// PW_CHANNEL=chrome for the installed Chrome.
const { chromium } = await import(process.env.PLAYWRIGHT ?? "/opt/homebrew/lib/node_modules/playwright/index.mjs");
import { mkdirSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
mkdirSync(root + "docs/assets", { recursive: true });

const browser = await chromium.launch(process.env.PW_CHANNEL ? { channel: process.env.PW_CHANNEL } : {});
const page = await browser.newPage({ viewport: { width: 1280, height: 560 }, deviceScaleFactor: 1.5 });
async function draw(html, file) {
  await page.setContent(`<style>*{box-sizing:border-box;margin:0}body{background:transparent}</style>${html}`, { waitUntil: "load" });
  await page.evaluate(() => document.fonts.ready);
  const path = `${root}docs/assets/${file}.png`;
  await page.locator("#c").screenshot({ path, omitBackground: true });
  console.log(`${file}.png ${Math.round(statSync(path).size / 1000)} KB`);
}

// Colours: Home Assistant's blue for the house, a cool cyan for the cold air, warm amber for heat.
const ha = "#41bdf5", cold = "#7fe3ff", warm = "#ffb547", ink = "#eef4fa", dim = "#9fb1c4";

// The air conditioner: a wall unit with its vane and three lines of air.
const ac = `
  <g transform="translate(700 300)">
    <clipPath id="ac"><rect width="230" height="78" rx="16"/></clipPath>
    <g clip-path="url(#ac)"><rect width="230" height="78" fill="#e9f1f8"/><rect y="54" width="230" height="24" fill="#d3dfea"/></g>
    <rect x="18" y="62" width="194" height="6" rx="3" fill="#9fb1c4"/>
    <circle cx="200" cy="24" r="5" fill="${cold}"/>
    <g stroke="${cold}" stroke-width="4" stroke-linecap="round" fill="none" opacity=".9">
      <path d="M40 96c10 18 -6 30 4 48"/>
      <path d="M115 96c10 18 -6 30 4 48"/>
      <path d="M190 96c10 18 -6 30 4 48"/>
    </g>
  </g>`;

// The cloud, with the two hosts the integration uses written below it in words, not addresses.
const cloud = `
  <g transform="translate(960 92)">
    <path d="M40 92h120a40 40 0 0 0 0-80a58 58 0 0 0-108 14a34 34 0 0 0-12 66z" fill="none" stroke="${ink}" stroke-width="4" stroke-linejoin="round"/>
    <text x="100" y="128" text-anchor="middle" font-size="17" fill="${dim}">IntesisHome cloud</text>
  </g>`;

// Home Assistant as a plain house outline in its own blue, with a door.
const house = `
  <g transform="translate(1070 312)">
    <path d="M10 70V36L60 -4L110 36V70a10 10 0 0 1-10 10H20a10 10 0 0 1-10-10z" fill="none" stroke="${ha}" stroke-width="4" stroke-linejoin="round"/>
    <path d="M48 80V52a12 12 0 0 1 24 0V80" fill="none" stroke="${ha}" stroke-width="4"/>
    <text x="60" y="112" text-anchor="middle" font-size="17" fill="${dim}">Home Assistant</text>
  </g>`;

// The paths between them: state comes up from the AC, commands go down from Home Assistant.
const paths = `
  <g fill="none" stroke-width="3" stroke-linecap="round" stroke-dasharray="2 10">
    <path d="M840 296C860 220 900 190 958 170" stroke="${cold}"/>
    <path d="M1130 300C1180 250 1190 210 1160 186" stroke="${ha}"/>
  </g>
  <circle cx="958" cy="170" r="5" fill="${cold}"/><circle cx="1160" cy="186" r="5" fill="${ha}"/>`;

await draw(`<style>
#c{position:relative;width:1280px;height:560px;border-radius:22px;overflow:hidden;color:${ink};
  font-family:-apple-system,"SF Pro Display","Segoe UI",Roboto,sans-serif;-webkit-font-smoothing:antialiased;
  background:#0e2236}
svg{position:absolute;inset:0;font-family:inherit}
.b{position:absolute;left:64px;top:52px;font-weight:700;font-size:27px;letter-spacing:-.01em}
.b span{color:${dim};font-weight:500}
.v{position:absolute;left:64px;top:150px;display:grid;gap:20px}
.v div{height:96px}.v strong{font-size:60px;line-height:64px;letter-spacing:-.035em}
.v p{font-size:17px;color:${dim};margin-top:4px}
</style>
<div id="c">
  <svg viewBox="0 0 1280 560">${paths}${cloud}${ac}${house}</svg>
  <div class="b">IntesisHome <span>for Home Assistant</span></div>
  <div class="v">
    <div><strong>Cool<span style="color:${cold}">.</span></strong><p>Mode, temperature, fan, swing and presets from Home Assistant</p></div>
    <div><strong>Watch<span style="color:${warm}">.</span></strong><p>Outdoor temperature, filter, alarms and Wi-Fi signal</p></div>
    <div><strong>Recover<span style="color:${ha}">.</span></strong><p>Cloud outages and password changes handled by itself</p></div>
  </div>
</div>`, "header");

await browser.close();
