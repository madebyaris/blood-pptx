# blood-pptx Deck Spec (.deck.md) — LLM Prompt Card
Emit a single UTF-8 document. Separate slides with `---` on its own line.
Optional frontmatter at top (between `---` lines):
  title, author, size (`16:9` | `4:3`), and `theme:` (2-space indented keys:
  `bg`, `fg`, `accent`, `accent2`, `muted`, `font_title`, `font_body`).
  Colors are `#RRGGBB` or `$token` (e.g. `$accent`).

Slide directives (top of slide, optional):
  @layout: blank | title | title-body | two-column | section | title-only
  @bg: #RRGGBB | $token
  @slot: left | right   (valid only on `two-column`)

Blocks:
  # Slide Title         (requires a layout with a title placeholder)
  ## Subtitle           (valid on `title` or `section` layouts)
  Plain paragraph text with **bold**, *italic*, `code`.
  - Bullet level 0      (indent 2 spaces per level, max level 8; `1.` numbered)
  ![alt](path.png){x=1in y=2in w=5in fit=contain}  (units: in, cm, pt, px)
  | Col A | Col B |     (pipe table; every row must match header column count)
  |---|---:|
  | Val 1 | 42 |
  ```chart bar|column|line|pie title="Chart Title"
  categories: Q1, Q2, Q3
  series "Revenue": 10, 20, 35
  ```                   (series count must match categories; `pie`: 1 series)
  :::notes
  Speaker notes text.
  :::

Rules:
- Never use `# Title` on `@layout: blank`.
- Never use `@slot: right` unless `@layout: two-column`.
- Keep all table rows equal width and all chart series equal length to `categories`.
