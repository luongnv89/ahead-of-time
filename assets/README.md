# Ahead of Time — brand assets

Logo system generated with the logo-designer skill. All files live in `logo/`
(SVGs + `png/` exports) and are dark-mode friendly by design: the brand
background is `#0A0A0A`, and `logo-white.svg` / `logo-black.svg` cover the
monochrome cases.

## Design rationale

**Symbol.** The mark is a minimal time-series chart: three ascending
off-white bars (observed daily scan counts from SANS ISC / DShield history,
climbing because scan waves build) with one neon-green segment detached above
the newest bar — the Timestral forecast for the next interval, held apart from
the past by a 2-unit gap. "Ahead of time" is drawn literally: the prediction
sits above and apart from the data it anticipates. No red-threat imagery, no
glow — calm precision.

**Construction.** Two flat layers on a 64×64 grid, corner radius 0, separated
by geometry (a gap), never by opacity or shadow — so the mark survives
monochrome variants and stays crisp at 16px. At 16px the gap renders as a
clean background column (verified by pixel inspection).

**Colors.**

| Role | Hex | Use |
|------|-----|-----|
| Background | `#0A0A0A` | dark dashboard base, brand background for mark/full/wordmark |
| Surface | `#111111` | cards, elevated panels |
| Border | `#262626` | hairlines, dividers |
| Muted | `#A1A1A1` | secondary text |
| Text / ink | `#FAFAFA` | primary text, observed-history bars |
| Accent | `#00FF41` | forecast segment, highlights only — never a background fill |

Contrast: ink `#FAFAFA` on `#0A0A0A` = 19.4:1 (mark ≥3:1 ✓, letters ≥4.5:1 ✓);
accent `#00FF41` on `#0A0A0A` = 14.5:1 ✓; `logo-black` `#1A1A1A` on `#FAFAFA`
≈ 16:1 ✓. The favicon draws its own `#0A0A0A` tile because no palette color
reaches 3:1 on both tab colors.

**Typography.** JetBrains Mono Bold, outlined to `<path>` letterforms (no
font dependency in any SVG/PNG). Monospace reads as instrumentation/telemetry,
fitting a forecasting tool. Licence: SIL OFL 1.1 (permits logo use). Casing:
lowercase "ahead of time".

## Files

```
logo/logo-mark.svg       canonical 64×64 mark (source of truth)
logo/logo-full.svg       330×72 mark + wordmark (brand background)
logo/logo-wordmark.svg   250×40 text only
logo/logo-icon.svg       512×512 app icon (rounded #0A0A0A tile)
logo/favicon.svg         16×16 simplified mark with own tile
logo/logo-white.svg      white lockup for dark backgrounds
logo/logo-black.svg      black lockup for light backgrounds
logo/png/                raster exports (rsvg-convert) + favicon.ico
logo/brand-showcase.html self-contained brand page
```

## Tailwind snippet

```js
colors: {
  brand: {
    bg: '#0A0A0A', surface: '#111111', border: '#262626',
    muted: '#A1A1A1', text: '#FAFAFA', accent: '#00FF41',
  }
}
```