---
name: sOCRates
description: A review dashboard organized by pull request and commit.
colors:
  bg: "#f0f5f4"
  panel: "#fff"
  text: "#142f35"
  muted: "#52686d"
  line: "#d6e2e1"
  hover: "#f5f9f8"
  chosen: "#def2ef"
  accent: "#006d68"
  good: "#127249"
  bad: "#b0392f"
  warm: "#945305"
  shade: "#fff2d6"
  dark-bg: "#091a21"
  dark-panel: "#10262f"
  dark-text: "#eef6f4"
  dark-muted: "#a0b7bc"
  dark-line: "#28414a"
  dark-hover: "#142e38"
  dark-chosen: "#173e44"
  dark-accent: "#7ce3ce"
  dark-good: "#86e1ae"
  dark-bad: "#ff998b"
  dark-warm: "#ffbf60"
  dark-shade: "#3e3426"
  tide: "#07333f"
  mint: "#89e6b1"
  amber: "#ffbd45"
typography:
  heading:
    fontFamily: "Public Sans, sans-serif"
    fontSize: "1.35rem"
    fontWeight: 680
    letterSpacing: "-.035em"
  repository:
    fontFamily: "Public Sans, sans-serif"
    fontSize: "15px"
    fontWeight: 650
    letterSpacing: "-.02em"
  body:
    fontFamily: "Public Sans, sans-serif"
    fontSize: "14px"
    lineHeight: 1.45
  action:
    fontFamily: "Public Sans, sans-serif"
    fontSize: "13px"
    fontWeight: 570
  hash:
    fontFamily: monospace
    fontSize: "12px"
rounded:
  control: "9px"
  activity: "12px"
  trail: "13px"
  panel: "16px"
spacing:
  action: "8px"
  column: "10px"
  workspace: "20px"
  inspector: "24px"
components:
  action:
    backgroundColor: "{colors.text}"
    textColor: "{colors.panel}"
    typography: "{typography.action}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
  action-hover:
    backgroundColor: "{colors.accent}"
  action-secondary:
    textColor: "{colors.text}"
    typography: "{typography.action}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
  filter-pressed:
    backgroundColor: "{colors.shade}"
    typography: "{typography.action}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
  search:
    textColor: "{colors.text}"
    rounded: "{rounded.control}"
    padding: "9px 12px"
  navigation:
    textColor: "{colors.muted}"
    height: "100%"
  row-selected:
    backgroundColor: "{colors.chosen}"
    padding: "15px 22px"
  trail:
    backgroundColor: "{colors.tide}"
    rounded: "{rounded.trail}"
---
# sOCRates design system

## Overview

**Review ledger**

Start with the owl and a slim navigation bar. Keep scan activity visible above the list so a running review stays distinct from the revision under inspection.

Use a quiet background and a single selected row. Repeat the repository and PR number in the inspector, then show the commit trail before the individual results.

**Key characteristics**

- Separate review and baseline labels
- A persistent scan strip and a linked revision trail
- Compact rows with aligned attempt counts

## Colors

### Primary

Teal marks active navigation, keyboard focus, links to commits and work in progress. Both themes keep the scan strip and revision trail tide blue. Mint connects published revisions. An uncovered head has an amber ring and a dashed incoming segment when a previous report exists.

### Neutral

Use the panel surface over the page background, muted text for supporting details and fine lines between rows. The dark theme substitutes the matching `dark-` values for the same CSS variables.

**The coverage rule.** Pair each result with its own label. A green baseline can sit beside an amber review gap. Use coral for failures or changed files and muted ink for unknown results.

## Typography

Public Sans uses tabular figures for counts and times. Panel headings lead, followed by repository names, regular body copy and compact controls. Use monospace for the seven-character trail labels and 13px monospace for ten-character attempt links.

## Layout

Center the shell at 94% width up to 1440px. Below the 68px header, the ledger and inspector scroll independently. Split the workspace in a 1.63 to 1 ratio with a 375px minimum inspector width.

Tighten spacing at widths up to 1180px or heights up to 820px. At 1120px wide, give the inspector 360px and hide the attempt bars. At 940px, switch between the ledger and a detail view with a back link. At 680px, wrap navigation onto its own line and put results below each PR title. At 380px, drop the filter icon.

## Elevation & Depth

Use flat panels with 1px borders and no shadows. A tinted row tracks the desktop selection. A subtler fill marks hover.

## Shapes

Controls have the smallest corner radius. The activity strip and plot sit between controls and the outer panels in roundness. Keep individual rows square so their separators meet the panel edges.

## Components

- **Navigation** marks the current section with a 3px underline. Hover changes the link to teal.
- **Search** puts the focus outline around the whole field. Other controls use an inset 2px outline. Trail links use amber focus on blue.
- **Needs attention** keeps its count visible. Pressing the filter adds an amber border and tinted fill.
- **Ledger rows** combine an icon and text for each result. Keep the numeric attempt count visible when the two bars disappear.
- **Revision trail** gives the selected commit a second ring. The ring expands once when motion is allowed.
- **Inspector actions** fill the first available link with the text color and invert its label. Hover turns that fill teal. Later links have a thin border and a light hover tint.

## Do's and Don'ts

### Do

- **Do** keep the commit label below its point and the report label above.
- **Do** show unavailable revisions in the inspector with a way back to the ledger.

### Don't

- **Don't** imply that matching managed files prove model coverage.
- **Don't** rely on color alone to identify the selected commit.
