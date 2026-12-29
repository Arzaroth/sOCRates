# sOCRates

## Platform

Private web dashboard for the maintainer of a GitHub App.

## Stack

Blood writes dashboard data. Caddy serves the Vite build of Vue 3 single-file components, Vue Router, TypeScript and CSS. pnpm installs build dependencies.

## Users

A maintainer checking open pull requests across repositories needs to distinguish review coverage from independent baseline checks and decide which git changes to inspect next.

## Capabilities and constraints

Select an exact revision, see the two attempts across the PR, inspect the last published head, and move between GitHub and Mergeval. Preserve the owl in [icon.png](icon.png). Keep scan progress visible in a compact desktop view and support a phone layout.

The dashboard is read-only. Keep review credentials, detailed reports and merge authority outside it. A missing revision must remain unavailable even when another head of the same PR exists.
