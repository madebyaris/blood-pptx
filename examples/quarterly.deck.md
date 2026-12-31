---
title: Q4 Engineering Review
author: Platform Team
size: 16:9
theme:
  bg: #0F172A
  fg: #F8FAFC
  accent: #38BDF8
  accent2: #818CF8
  font_title: Carlito
  font_body: Carlito
---
@layout: title
# Q4 Engineering Review
## Latency, Memory & Shipping Velocity

:::notes
Welcome everyone. Keep intro under 2 minutes.
:::
---
@layout: title-body
# Key Highlights

- Cut p50 extract-text latency by **8x**
  - Replaced linear ZIP scans with SIMD-backed maps
  - Added zero-DOM SAX text extraction
- Kept 400 MB media decks under **25 MB RSS**
  - Streamed untouched ZIP entries in 64 KiB chunks

:::notes
Point out that all gains are 100% pure Blood with zero C deps.
:::
---
@layout: two-column
# Benchmarks & Architecture

@slot: left
| Deck | v0.1 (ms) | v0.2 (ms) |
|---|---:|---:|
| 10 slides | 1.6 | 0.9 |
| 100 slides | 8.7 | 2.1 |
| 1,000 slides | 131.3 | 12.4 |

@slot: right
```chart column title="Extract-Text Latency (ms)"
categories: 10s, 100s, 1000s
series "v0.1": 1.6, 8.7, 131.3
series "v0.2": 0.9, 2.1, 12.4
```
---
@layout: title-only
# System Diagram

![Pipeline architecture](./diagram.png){x=1.5in y=1.8in w=10in fit=contain}
