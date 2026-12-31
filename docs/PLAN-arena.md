# `blood-pptx` Arena DOM Plan (Edit Path)

> **Repository:** `madebyaris/blood-pptx` (`main` @ `01d7477`)
> **Toolchain:** Blood `0.0.28` (`#de7e0ab5`, store vintage `#b6a0044a`)
> **Date:** 2026-12-31
> **Hard Rule:** Blood `std` + Anomaly first-party `pkg/` (`source: .Blood`) only. No FFI, no native/C code, no third-party Blood packages, no process spawn (`.Process` forbidden). `python3 tools/check_no_external_deps.py` must pass.
> **Goal:** Replace the clone-heavy value DOM (`src/xml_dom.blood`) on the edit path with a per-part index-handle arena (`ArenaDoc`), interned names, and zero-copy source-buffer spans (copy-on-write for edited text). Mutate in place with zero whole-tree clones, free each part's pool once written, keep untouched parts byte-identical (raw passthrough), and serialize edited parts losslessly (unknown elements, namespaces, comments, CDATA, PIs, and `mc:AlternateContent`).

---

## 1. Baseline Profile (`main` @ `01d7477`, Blood 0.0.28 `--release`)

Measured locally on this VM (Linux 6.12.120+ x86_64, `intel-f6m207-kvm`, Blood `0.0.28`).
- **Wall time & peak RSS:** Isolated child processes via `os.wait4` (`ru_maxrss`), median of 5 runs (+1 warmup; 3 runs + 1 warmup for `mem_budget_1000x400mb`), using uninstrumented `blood build --release bppt.main`.
- **Allocations, bytes, and buffer copies:** `blood profile --release --alloc --runs 1 --warmup 0 --no-checksum bppt.main -- <args>`.
- **Operations profiled:**
  - `edit_one_run`: `bppt edit1-nosave <deck> BENCHEDIT` (open streaming, edit first run on slide 1, no save).
  - `save`: `bppt edit1 <deck> BENCHEDIT -o out.pptx` (open streaming, edit first run on slide 1, save streaming).
  - `replace_text_all`: `bppt replace-text <deck> --find slide --replace deck --out out.pptx` (replaces `"slide"` → `"deck"` across every slide: 50 hits on `std_10`, 500 on `std_100`, 5,000 on `std_1000`/`mem_budget_1000x400mb`, 4,000 on `text_heavy_100`).

### 1.1 Baseline Matrix (All 5 Decks × 3 Ops)

| Deck (Size) | Op | Wall (ms) | Peak RSS (MB) | Allocs | Alloc Bytes | B/alloc | Buf-Copies |
|---|---|---:|---:|---:|---:|---:|---:|
| `std_10` (27.8 KB) | `edit_one_run` | 1.23 | 13.45 | 5.0K | 885.5 KiB | 181.5 | 3.7K |
| `std_10` (27.8 KB) | `save` | 1.68 | 13.45 | 6.3K | 1.4 MiB | 236.0 | 4.5K |
| `std_10` (27.8 KB) | `replace_text_all` | 3.12 | 13.45 | 21.6K | 3.9 MiB | 188.5 | 18.8K |
| `std_100` (219.4 KB) | `edit_one_run` | 1.82 | 13.45 | 10.1K | 2.1 MiB | 218.8 | 4.5K |
| `std_100` (219.4 KB) | `save` | 3.42 | 13.45 | 14.9K | 3.5 MiB | 249.0 | 5.3K |
| `std_100` (219.4 KB) | `replace_text_all` | 17.28 | 13.45 | 211.8K | 35.2 MiB | 174.4 | 186.9K |
| `std_1000` (2.14 MB) | `edit_one_run` | 9.84 | 13.45 | 60.5K | 12.2 MiB | 211.8 | 11.7K |
| `std_1000` (2.14 MB) | `save` | 22.95 | 13.45 | 99.5K | 21.2 MiB | 223.0 | 12.5K |
| `std_1000` (2.14 MB) | `replace_text_all` | **169.05** | 24.54 | **2.11M** | **347.9 MiB** | 172.6 | **1.87M** |
| `text_heavy_100` (300.8 KB) | `edit_one_run` | 5.91 | 13.45 | **64.5K** | **10.4 MiB** | 169.3 | **53.6K** |
| `text_heavy_100` (300.8 KB) | `save` | 7.82 | 13.45 | **81.4K** | **13.9 MiB** | 178.6 | **66.2K** |
| `text_heavy_100` (300.8 KB) | `replace_text_all` | **259.92** | 24.50 | **3.12M** | **471.2 MiB** | 158.4 | **2.77M** |
| `mem_budget_1000x400mb` (422.3 MB) | `edit_one_run` | 11.07 | 13.45 | 61.4K | 12.9 MiB | 220.6 | 12.1K |
| `mem_budget_1000x400mb` (422.3 MB) | `save` | 523.90 | 13.45 | 101.1K | 24.2 MiB | 250.7 | 12.9K |
| `mem_budget_1000x400mb` (422.3 MB) | `replace_text_all` | **1,503.57** | **826.13** | **2.15M** | **1,921.6 MiB** | 935.2 | **1.90M** |

**Key findings from the baseline:**
1. **`text_heavy_100` `replace_text_all` allocates 471.2 MiB across 3.12M allocations (2.77M buffer copies) to edit a 300.8 KB file** — a **1,600× byte amplification** caused almost entirely by `clone<Buf_XmlNode>` (**201.7 MiB / 1.26M calls**) and `clone<Buf_XmlAttr>` (**104.3 MiB / 1.10M calls**).
2. **`text_heavy_100` `edit_one_run` allocates 10.4 MiB / 64.5K allocs** just to change a single run on slide 1 (53.6K buffer copies). Adding `save` adds another **16.9K allocs / 3.5 MiB** mostly from `serialize_elem` cloning every element in slide 1.
3. **`mem_budget_1000x400mb` `replace_text_all` blows the memory budget at 826.13 MB RSS and 1,921.6 MiB allocated** for two compounding reasons:
   - `cli/src/main.blood:418` (`run_replace`) calls `Presentation.open` instead of `Presentation.open_streaming`, loading the entire 422 MB ZIP into memory (`std.os.read_file` 768 MiB + `zip.Archive.from_bytes_with` 402.4 MiB + `zip.Archive.to_bytes` 402.7 MiB = 1,573 MiB of ZIP churn).
   - `Presentation.replace_text_in` (`src/extract.blood:327-350`) retains all 1,000 parsed `XmlDoc` trees in `prs.slides[i].doc` until `prs` drops (even after `flush` writes them), adding 348 MiB of DOM churn and +11 MB of retained slide-tree RSS.

### 1.2 Exact Clone & Allocation Hotspots (`file:line`)

| Hotspot | File & Lines | Observed Cost (`text_heavy_100` / `std_1000` `replace_text_all`) | Root Cause |
|---|---|---|---|
| **Recursive `XmlNode` / `XmlAttr` vector deep-clones** | `src/xml_dom.blood:141,156,174,372,390,411-502` | **201.7 MiB** (1.26M× `clone<Buf_XmlNode>`) + **104.3 MiB** (1.10M× `clone<Buf_XmlAttr>`) on `text_heavy_100`; **122.9 MiB** + **62.0 MiB** on `std_1000` | Every `XmlElem` owns `Vec<XmlAttr>` (48B/elem) and `Vec<XmlNode>` (80B/elem). Value-returning helpers (`find`, `find_all`, `with_child_replaced`, `with_child_appended`, `with_children_removed`, `with_child_inserted_after/before`) and `serialize_elem(c.clone(), ...)` deep-clone subtrees at every recursion level. |
| **Tokenize + `build_subtree` two-pass cloning** | `src/xml_dom.blood:202,224,231,252,253,262,272` | **72.0 MiB** (~175K allocs) on `text_heavy_100`; **69.7 MiB** (~108K allocs) on `std_1000` | `tokenize` allocates an owned `Vec<FlatTok>` with owned `str` names, owned `Vec<XmlAttr>` per tag, and decoded `str` text. `build_subtree` then clones `toks[pos]` (`:252`), clones `t0.attrs` (`:253`), and clones `toks[p]` (`:262`) on every token. |
| **`serialize_elem` recursive element clone** | `src/xml_dom.blood:372,390` | **11.4 MiB** (65.6K×) on `text_heavy_100`; **9.7 MiB** (55.0K×) on `std_1000` | `XmlDoc.to_bytes` passes `doc.root.clone()`, and `serialize_elem` loops `for chr in e.children` and calls `serialize_elem(c.clone(), mut out)`. |
| **`replace_in_elem` / `replace_in_paragraph` full-tree rebuild** | `src/extract.blood:260-321,340-345` | **6.0 MiB** direct (`:316`) + majority of the 306 MiB `clone<Buf_XmlNode/Attr>` above | `replace_in_elem` clones `doc.root` (`:341`) and rebuilds every ancestor `XmlElem` from root down to every `<a:p>`, even when a subtree has zero matches (`replace_in_paragraph` clones `p`, `c`, `r`, `t` at `:274,281,286,293,296,299`). |
| **`do_edit` / `edit_shape_in_elem` / `with_slide_sp_tree`** | `src/slide.blood:68-101,116-144,146-217,219-231` | Drives **64.5K allocs / 10.4 MiB** on `text_heavy_100` `edit_one_run` | `edit_one_run` calls `slide.shapes(prs)` (`:239`, parses slide 1 without caching) then `slide.set_shape_text` → `do_edit` (`:220`, **re-inflates and re-parses slide 1 a second time**), clones `doc` (`:221`), clones `tree` (`:222`), scans via `find_shape_elem` (`:374-390`, cloning every child), rebuilds the entire `spTree` via `edit_shape_in_elem` (`:130-143`), rebuilds `cSld` + `root` via `with_slide_sp_tree` (`:90-101`). |
| **Dirty `XmlDoc` retained after `flush` & cloned during `flush`** | `src/presentation.blood:305,322,324` | Clones every dirty `XmlDoc` on save (`:322`) and keeps all dirty `XmlDoc`s live in `prs.slides[i].doc` until `Presentation` drops | `match prs.slides[i].doc.clone()` deep-clones each dirty slide tree right before serializing it, and never sets `prs.slides[i].doc = .None` after `opc_put`. |
| **`qn_local` per-call string slice clone** | `src/xml_dom.blood:40-49` | Contributes to **90.8K× / 5.9 MiB** `clone<Str>` on `text_heavy_100` | Every `c.named("p")` scans for `:` and allocates/returns an owned `str` via `name[i + 1..].clone()`. |
| **`bppt replace-text` non-streaming open** | `cli/src/main.blood:418` | **1,573 MiB** allocs / **826 MB RSS** on `mem_budget_1000x400mb` | Uses `Presentation.open` instead of `Presentation.open_streaming`. |

---

## 2. Arena DOM Architecture & Blood 0.0.28 Ownership Analysis

### 2.1 What Blood 0.0.28 Ownership, Slices, and Arenas Allow (Verified Against Toolchain)

All claims below were verified against Blood `0.0.28` (`#de7e0ab5`) stdlib/package sources and empirically tested with `blood check` / `blood test` in a standalone probe package:

| Mechanism | Blood 0.0.28 Source Reference | What It Allows / Forbids | Role in `blood-pptx` Arena DOM |
|---|---|---|---|
| **Typed index arena** `std.arena.Arena<Id, T>` | `std/arena.blood` (`struct Arena<Id, T>`, `@derive(std.arena.Ordinal)`, `alloc`, `at_view -> view T from { a }`, `update_at(mut a, id, \|mut T\| -> ())`) | Contiguous `buf<T>` indexed strictly by typed `Copy` ordinal (`u32`). `at_view` borrows in place without `Clone`; `update_at` mutates in place without cloning. | **Primary storage** for `nodes`, `attrs`, `names`, and `owned_texts` inside `ArenaDoc`. |
| **Scoped bump region** `provide { std.mem.Arena }` | `std/mem.blood` (`pub service std.mem.Arena`), `share/guide/ownership.md` rule 10 | Views allocated in a `provide { std.mem.Arena }` block cannot escape the block (`view_escapes` / `region_escape_return`). `Vec<T>`/`Map<K,V>` have no allocator type parameter in 0.0.28 (`docs/MEMORY.md`). | **Not used** for retained `ArenaDoc`s. |
| **Chained 1 MiB slab** `std.arena.SlabArena` | `std/arena.blood` (`SlabArena`, linear `SlabGuard`, `alloc_bytes -> u64`) | Linear raw-byte bump allocator returning byte offsets (`u64`), not typed views; minimum 1 MiB per slab (too large per slide when a slide XML is 3–40 KB). | **Not used** per part. |
| **Self-referential struct** (`source: str` + `Vec<view str>` in one struct) | `share/guide/ownership.md` rules 4, 9, 11, 14; empirically tested with `blood check` | **FORBIDDEN.** Rejected with `[access] rejected view_escapes` AND `[access] rejected live_view: cannot mutate or move s while view v borrows it`. | **Cannot** store `view str` directly inside a retained `ArenaDoc` that also owns `source`. |
| **Externally-borrowed view struct** (`enum CowText { Borrowed(view str), Owned(str) }`, `fn parse(src: str) -> BorrowedDoc from { src }`) | `share/guide/ownership.md` rules 9, 11, 12; empirically tested — `blood check` **PASSES** | **ALLOWED** when `src` lives in the caller's stack frame and `BorrowedDoc` never escapes that frame. | Viable for purely transient single-pass edits, **not** for retained `Presentation.slides[i].doc` (which must own its buffer across API calls). |
| **Owned `source: Vec<u8>` (or `str`) + `Copy` `Span { start: u32, len: u32 }` + `-> [u8] from { doc }` / `-> view str from { doc }`** | `share/guide/ownership.md` rule 9; `share/guide/bytes.md` (`str` auto-borrows to `[u8]`); empirically tested — `blood test` **PASSES** | **ALLOWED** for both retained AND transient docs! Zero self-referential borrows; `doc.text_bytes(ref) -> [u8] from { doc }` returns a zero-copy slice into either `doc.source` or `doc.owned_texts[i]` (because `let b: [u8] = doc.owned_texts[i]` borrows without copying). | **Chosen design** for `ArenaDoc`. |
| **Zero-alloc byte-slice map lookup** `Map<Vec<u8>, V>.index_of_slice(slice: [u8])` | `share/guide/perf.md:57` (`Byte keys: Map<Vec<u8>, V> + m.index_of_slice(data[a..b])?`) | Looks up a `[u8]` slice in a `Map<Vec<u8>, NameId>` without allocating a temporary `Vec<u8>` or `str` on hit. | **Used** in `NameTable.intern_bytes` to intern tag/attr names directly from `xml.Scanner` offsets. |
| **Single-`push` offset stability in `pkg/xml`** | `pkg/xml/scanner.blood:85-96`, `pkg/xml/types.blood:8-48` | When `scanner.push(src)` is called once followed by `scanner.finish()`, `scanner.buf` is never compacted. Every `Token` and `Attribute` byte offset (`start`, `end`, `name_start`, `name_end`, `prefix_end`, `local_start`, `body_start`, `body_end`, `value_start`, `value_end`, `quote`) indexes `src` 1:1. | **Used** to build `ArenaDoc` in a single streaming pass over `scanner.next()` with **zero** `Vec<FlatTok>` intermediate allocation and **zero** per-token string allocations. |

**Fallback if borrowed return slices hit `view_escapes` at any specific call site:**
1. **Direct indexing at the call site:** Because `Span { start: u32, len: u32 }` is `Copy`, any caller holding `doc: ArenaDoc` can slice `doc.source.view_of()[sp.start..sp.start + sp.len]` directly without passing a view through a helper or `Option<view T>` (note `traps.md:36`: generic `.clone()` through `get_view` can hit `view_escapes`).
2. **Short-string SSO (`<=23` bytes inline):** In Blood 0.0.28 (`ownership.md:36`, `bytes.md:10`), `str` is 24 bytes with **up to 23 bytes stored inline (zero heap allocation)**. Almost all XML tag names (`p:sp`, `a:t`, `a:rPr`), attribute names (`cx`, `cy`, `r:id`, `val`), and numeric attribute values (`12192000`, `1`) fit inline with zero heap allocations even when returned as owned `str` to high-level parsers.

---

### 2.2 Data Structure Design (`src/xml_arena.blood`)

#### Handle Types & Sentinels
All handles are 4-byte `Copy` ordinals (`std.arena.Ordinal`), preventing accidental mixing of node, attribute, name, and text indices:

```blood
namespace blood_pptx

pub const NO_IDX: u32 = 0xFFFF_FFFFu32

@derive(Copy, Eq, Show, std.arena.Ordinal)
pub struct NodeId { pub raw: u32 }

@derive(Copy, Eq, Show, std.arena.Ordinal)
pub struct AttrId { pub raw: u32 }

@derive(Copy, Eq, Show, std.arena.Ordinal)
pub struct NameId { pub raw: u32 }

@derive(Copy, Eq, Show, std.arena.Ordinal)
pub struct TextId { pub raw: u32 }

@derive(Copy, Eq, Show)
pub struct Span {
    pub start: u32
    pub len: u32
}
```

#### Source-Slice & Copy-on-Write Union (`TextRef`)
Untouched text, attribute values, raw nodes (comments/CDATA/PIs), and XML declarations stay as raw byte spans into `doc.source`. Edited or newly constructed values append to `doc.owned_texts` (copy-on-write):

```blood
@derive(Copy, Eq, Show)
pub enum TextRef {
    /// Empty string (0 bytes).
    Empty
    /// Byte span into `doc.source`, still XML-escaped as in the original file.
    /// Serialized verbatim via `out.push_bytes(src[s..e])` (zero decode, zero re-escape).
    /// Decoded lazily on read only if `&` is present (`std.bytes.find_byte`).
    SourceRaw(Span)
    /// Index into `doc.owned_texts`: decoded UTF-8 text/attr value from an edit or builder.
    /// Escaped via `xml.escape_text` / `xml.escape_attr` on serialize.
    OwnedDecoded(TextId)
    /// Index into `doc.owned_texts`: raw XML fragment (comment, CDATA, PI, decl).
    /// Serialized verbatim via `out.push_str`.
    OwnedRaw(TextId)
}
```

Why `SourceRaw(Span)` beats eager decoding:
- **Zero allocations on parse** for every untouched attribute value, text node, comment, CDATA, PI, and unknown element.
- **Zero decode + zero re-escape on serialize** for untouched parts of an edited slide (e.g., editing 1 run on a 40-paragraph `text_heavy_100` slide writes the other 119 runs and ~1,000 attributes via raw `memcpy` from `doc.source`!).
- **Lossless entity & quote preservation:** Untouched attribute values keep their exact entity encoding and original quote byte (`"` vs `'`).

#### Name Interning (`NameTable`)
Each `ArenaDoc` interns every qualified name once (typically 25–60 distinct names per OOXML slide, vs 1,500–20,000 element/attribute instances):

```blood
pub struct InternedName {
    /// Qualified name (e.g. "p:sp", "a:t", "r:id", "xmlns:mc").
    /// Uses SourceRaw when parsed from `doc.source`, OwnedRaw when created via builder.
    pub qname: TextRef
    /// Byte offset of local name within `qname` (0 if unprefixed; index after ':' if prefixed).
    /// Eliminates `qn_local()` scanning and `str` cloning completely.
    pub local_offset: u16
    /// Byte length of prefix (0 if unprefixed).
    pub prefix_len: u16
}

pub struct NameTable {
    pub entries: std.arena.Arena<NameId, InternedName>
    /// Fast zero-alloc lookup via `by_qname.index_of_slice(qname_bytes)` (Blood perf.md:57).
    priv by_qname: Map<Vec<u8>, NameId>
}
```

- On parse: `token.qualified(buf)` gives `qname_bytes: [u8]` and `token.local_start - token.name_start` gives `local_offset` directly from `xml.Token` — no colon scan!
- `NameTable.intern_span(mut nt, src: [u8], name_start: u64, name_end: u64, prefix_end: u64, local_start: u64) -> NameId`:
  - Probes `nt.by_qname.index_of_slice(src[name_start..name_end])`.
  - Hit (98%+ of tags/attrs): returns existing `NameId` in O(1) with **0 allocations**.
  - Miss (~40 times per slide): inserts `qname_bytes.to_vec()` key and allocates `InternedName { qname: .SourceRaw(Span { ... }), ... }`.
- `doc.named(node_id, "sp")` compares `local_bytes(doc, node.name)` against `"sp"` via `std.bytes.eq` — **0 allocations**.

#### Node & Attribute Pools (Intrusive Linked Lists — Zero Per-Node `Vec`s)
Each `Node` is a fixed-size `Copy` struct (~44 bytes) and each `Attr` is a fixed-size `Copy` struct (~24 bytes), stored densely in `std.arena.Arena`:

```blood
@derive(Copy, Eq, Show)
pub enum NodeKind {
    Element
    Text
    Raw
}

@derive(Copy, Eq, Show)
pub struct Attr {
    pub name: NameId
    pub value: TextRef
    /// Original delimiter byte: 34u8 (`"`) or 39u8 (`'`).
    pub quote: u8
    /// Next attribute on the same element, or `NO_IDX`.
    pub next: u32
}

@derive(Copy, Eq, Show)
pub struct Node {
    pub kind: NodeKind
    /// Element qualified name (valid when `kind is .Element`).
    pub name: NameId
    /// Text or Raw payload (valid when `kind is .Text | .Raw`).
    pub text: TextRef
    /// Parent element index, or `NO_IDX` for root / detached.
    pub parent: u32
    /// Intrusive doubly-linked child list (`NO_IDX` when empty/end).
    pub first_child: u32
    pub last_child: u32
    pub prev_sibling: u32
    pub next_sibling: u32
    /// Intrusive singly-linked attribute list (`NO_IDX` when empty).
    pub first_attr: u32
    pub last_attr: u32
}

pub struct ArenaDoc {
    /// Owned, BOM-stripped UTF-8 source bytes of the XML part.
    /// Empty for freshly constructed documents.
    pub source: Vec<u8>
    pub nodes: std.arena.Arena<NodeId, Node>
    pub attrs: std.arena.Arena<AttrId, Attr>
    pub names: NameTable
    pub owned_texts: std.arena.Arena<TextId, str>
    pub root: NodeId
    pub has_decl: bool
    pub decl: TextRef
    pub prolog: Vec<TextRef>
    pub epilog: Vec<TextRef>
}
```

**Memory & allocation footprint comparison (one `text_heavy_100` slide, ~1,250 elements, ~1,400 attrs, ~40 KB XML):**
- **Old `XmlDoc`:** ~1,250 `Vec<XmlNode>` heap allocs + ~1,400 `Vec<XmlAttr>` heap allocs + ~4,000 `str` allocs + `Vec<FlatTok>` intermediate = **~6,650 allocs** just to parse, plus **~58,000 allocs** to edit one run!
- **New `ArenaDoc`:**
  - `source`: 1 alloc (moved directly from `opc_get` `Vec<u8>` — 0 extra copy if no BOM!).
  - `nodes`: `Arena.with_capacity(src.len() / 24)` → **1 alloc** (~55 KB).
  - `attrs`: `Arena.with_capacity(src.len() / 24)` → **1 alloc** (~35 KB).
  - `names`: ~45 interned keys → **~50 small allocs** (or ~5 with pre-sized `Map`).
  - `owned_texts`: **0 allocs** on parse; **1 alloc** per edited run!
  - **Total for parse + in-place edit + serialize:** **<100 allocs** (vs **81,400 allocs** today — a **~800× reduction** on slide DOM ops!).

#### Single-Pass Parser (`ArenaDoc.parse_part`)
1. Take `move data: Vec<u8>` (strip 3-byte UTF-8 BOM only if present; if absent, `doc.source = move data` with zero copy).
2. Feed `doc.source.view_of()` once into `xml.Scanner` (`push` + `finish`).
3. Maintain an explicit `open_stack: Vec<NodeId>` (no recursion, no `Vec<FlatTok>`).
4. For each `xml.Step.Token { token }`:
   - `.StartTag` / `.EmptyTag`: intern `NameId` from `token.name_start..name_end`, allocate `Node`, attach attributes via `token.attrs(buf)` (each `Attr` records `SourceRaw(Span { value_start, value_end - value_start })` and `quote: a.quote`), link as last child of `open_stack.last()`. Push onto `open_stack` if `.StartTag`.
   - `.EndTag`: verify local name matches top of `open_stack` (preserving exact `PptxError.InvalidPart` checks), pop `open_stack`.
   - `.Text`: if inside root, allocate `.Text` node with `SourceRaw(Span { body_start, body_end - body_start })`; if outside root, verify `is_all_space_bytes(src[body_start..body_end])`.
   - `.Comment` | `.Cdata` | `.Pi` | `.Declaration`: record `SourceRaw(Span { start, end - start })` in `decl` / `prolog` / `epilog` or as `.Raw` child node (preserving comments, CDATA, PIs, and `mc:AlternateContent` verbatim).
5. Drop `xml.Scanner` immediately at end of `parse_part`.

#### Zero-Clone In-Place Tree Operations
- `doc.append_child(parent: NodeId, child: NodeId)` — O(1) pointer update via `update_at`.
- `doc.insert_before(ref_id: NodeId, new_id: NodeId)` / `doc.insert_after(ref_id: NodeId, new_id: NodeId)` — O(1).
- `doc.detach(id: NodeId)` — O(1) unlink from parent & siblings (unlinked nodes stay inert in the pool and are freed when the part's `ArenaDoc` drops; no compaction needed because edits are bounded per part).
- `doc.replace_child(old_id: NodeId, new_id: NodeId)` — O(1) splice in place.
- `doc.set_attr(elem: NodeId, name: str, move value: str)` — O(attrs_on_elem) in-place update or O(1) append.
- `doc.remove_attr(elem: NodeId, name: str) -> bool` — O(attrs_on_elem) unlink.
- `doc.set_element_text(elem: NodeId, move text: str)` — detaches old children (or reuses existing single `.Text` child in place!) and sets `.OwnedDecoded(text_id)`.
- `doc.to_bytes() -> Vec<u8>` — iterative or non-cloning recursive walk over `NodeId` into `std.bytes.Bytes.with_capacity(doc.source.len() + 256)`:
  - `SourceRaw(sp)` → `out.push_bytes(doc.source.view_of()[s..e])` (raw `memcpy`).
  - `OwnedDecoded(tid)` → `xml.escape_text(mut out, s)` or `xml.escape_attr(mut out, s)`.
  - `OwnedRaw(tid)` → `out.push_str(s)`.
  - Preserves original `decl` if `has_decl`, `prolog`, `epilog`, original attribute order & quotes, and empty-element `<tag/>` vs `<tag>...</tag>` form.

---

### 2.3 Per-Part Arena Lifecycle & Memory Release

1. **Lazy open:** `SlideState.doc: Option<ArenaDoc>` stays `.None` until first read or edit on that slide. Untouched slides never parse and stay raw-compressed in `prs.archive` (byte-identical passthrough on save).
2. **Free on flush:** In `Presentation.flush(mut prs)` (`src/presentation.blood:319-333`):
   - Take the dirty `ArenaDoc` out with `std.mem.replace(mut prs.slides[i].doc, .None)` (zero clone!).
   - Serialize `bytes = doc.to_bytes()` and `opc_put(mut prs.archive, uri, bytes.view_of(), .Deflated)?`.
   - `doc` drops at end of the loop iteration — **immediately freeing `source`, `nodes`, `attrs`, `names`, and `owned_texts`**!
   - Same for `prs.ct_doc_cache` when `ct_dirty` is flushed.
3. **Streaming per-slide bulk replace (`Presentation.replace_text_in`):**
   - For each slide `i`:
     - If `prs.slides[i].doc` is `.Some(_)`, edit it in place; otherwise parse temporary `ArenaDoc` from `opc_get(prs.archive, uri)`.
     - Run in-place `replace_in_arena(mut doc, find, replace, mut count)`.
     - **Fast pre-check before parsing (optional optimization for non-matching slides):** For untouched slides where `prs.slides[i].doc` is `.None`, if `find` has no XML special chars (`& < >`) and `!bytes_contains(raw_xml, find)` — wait: `find` can span across two `<a:t>` runs (`"Hel"` + `"lo world"` in `extract_replace_tests.blood:36-39`), so we MUST NOT skip based on raw substring match! Keep full `ArenaDoc` parse per slide (fast with arena: ~0.05 ms/slide on `std_1000`).
     - If `count > before` AND the slide was not previously cached in `prs.slides[i].doc`: serialize immediately (`doc.to_bytes()`), `opc_put(mut prs.archive, uri, ...)`, and **drop `doc` before moving to slide `i + 1`**! That keeps peak RSS during `replace_text_all` on 1,000 slides flat at **1 slide's arena (~150 KiB)** instead of 1,000 arenas!
4. **Fix `bppt replace-text` (`cli/src/main.blood:418`):**
   - Switch `Presentation.open(path.clone())` → `Presentation.open_streaming(path.clone())`. Combined with per-slide arena drop, `mem_budget_1000x400mb replace_text_all` drops from **826 MB RSS → <20 MB RSS**.
5. **Eliminate double-parse in `edit1`:**
   - In `Slide.shapes(slide, prs)` vs `Slide.set_shape_text(slide, mut prs, ...)`: `Slide.shapes` takes read-only `prs: Presentation` so it cannot populate `prs.slides[i].doc`, which is fine for read-only callers. Add a `Presentation.edit_first_run` or keep `Slide.shapes` + cache-on-mut, AND in `do_edit` (`src/slide.blood:219`) mutate `prs.slides[i].doc` **in place** via `std.mem.replace(mut prs.slides[i].doc, .None)` → edit `mut doc` → put back `.Some(move doc)`. Zero whole-slide clones!

---

### 2.4 API Migration Plan

#### Public APIs — 100% Signature-Preserved
Every user-facing API in `blood_pptx` keeps its exact signature and behavior:
- `Presentation`: `new`, `new_with_size`, `from_bytes`, `open`, `open_streaming`, `to_bytes`, `save`, `save_streaming`, `slide_width`, `slide_height`, `set_slide_size`, `slide_count`, `slide`, `add_slide`, `remove_slide`, `reorder_slide`, `core_properties`, `set_core_properties`, `slide_layouts`, `slide_masters`, `extract_text`, `replace_text_in`, `from_spec`, `from_spec_file`, `register_file_media`.
- `Slide`: `shapes`, `add_textbox`, `add_autoshape`, `add_connector`, `add_picture`, `add_table`, `add_chart`, `set_shape_text`, `set_shape_fill`, `set_shape_line`, `set_shape_rect`, `remove_shape`, `shape_text`, `background_color`, `set_background_color`, `notes_text`, `set_notes_text`, `set_shape_table`.
- Value types: `Shape`, `TextFrame`, `Paragraph`, `Run`, `FontStyle`, `Table`, `Row`, `Cell`, `Chart`, `CategoryChartData`, `CoreProperties`, `SlideText`, `DeckSpec`, `PreviewOptions`, `PptxError`.
- CLI (`bppt`): all existing subcommands and flags unchanged.

#### Internal Migration by Module

| File | Current DOM Usage | Migration to `ArenaDoc` |
|---|---|---|
| `src/xml_arena.blood` *(new)* | — | Implement `ArenaDoc`, `NodeId`/`AttrId`/`NameId`/`TextId`, `Span`, `TextRef`, `NameTable`, single-pass `parse_part`, in-place tree ops, and `to_bytes`. |
| `src/xml_dom.blood` | 54 refs (`XmlDoc`/`XmlElem`/`XmlNode`/`XmlAttr`) | Keep during incremental milestones (M1–M4) so tests stay green at every commit. In M5, either retire `XmlDoc` if no external callers exist or keep `XmlDoc` as a thin compatibility layer / remove unused clone-heavy helpers (`with_child_*`) once all internal modules migrate. |
| `src/presentation.blood` | 30 refs (`SlideState.doc`, `pres_doc`, `ct_doc_cache`, `tpl_slide_cache`) | Change `SlideState.doc: Option<ArenaDoc>`, `pres_doc: ArenaDoc`, `ct_doc_cache: Option<ArenaDoc>`. Remove `tpl_slide_cache` (parse template bytes directly or keep template `str`). `flush` moves `ArenaDoc` out with `std.mem.replace(..., .None)`, serializes, and drops. `add_slide`/`remove_slide`/`reorder_slide`/`set_slide_size`/`prs_ensure_override`/`prs_ensure_default` mutate `pres_doc` and `ct_doc_cache` in place via `NodeId`! |
| `src/slide.blood` | 48 refs (`do_edit`, `edit_shape_in_elem`, `apply_edit`, `with_slide_sp_tree`, `set_background_color`, `set_notes_text`, `set_shape_table`, `add_*`) | Replace `edit_shape_in_elem` + `with_slide_sp_tree` with `find_shape_node(doc, sp_tree_id, sid) -> Option<NodeId>` + in-place `apply_edit_arena(mut doc, shape_id, ...)`. Mutate `prs.slides[i].doc` in place (via `std.mem.replace` take/put-back). All `add_*` append directly into `sp_tree_id` without cloning `spTree`, `cSld`, or `root`. |
| `src/extract.blood` | 8 refs (`replace_text_in`, `replace_in_elem`, `replace_in_paragraph`, `with_run_text`) | Replace `replace_in_elem` / `replace_in_paragraph` with `replace_in_arena(mut doc, node_id, find, replace, mut count)`: walks `NodeId`s in place; for each `<a:p>`, gathers run `<a:t>` `NodeId`s, computes concatenated text only once, and if matched mutates the first run's `<a:t>` in place (`doc.set_element_text`) and clears subsequent runs' `<a:t>` in place — **zero tree clones**! Flush+drop each modified slide immediately when not previously cached. |
| `src/shape.blood`, `src/text.blood`, `src/table.blood` | 70 + 32 + 12 refs (`parse_*`, `build_*`) | Convert `parse_*(doc: ArenaDoc, id: NodeId)` to borrow `doc` and walk `NodeId`s with zero clones. Convert `build_*(mut doc: ArenaDoc, parent: NodeId, ...)` to emit nodes directly into `doc` under `parent`. |
| `src/opc.blood`, `src/props.blood`, `src/chart.blood` | 8 + 9 + 81 refs | `opc_load_rels`/`ct_sets`: parse via `ArenaDoc` (or lightweight `xml.Scanner` SAX pass like `extract.blood`, even fewer allocs!). `props.blood` and `chart.blood`: migrate to `ArenaDoc` in M4 (low-frequency parts, straightforward mechanical swap). |
| `src/spec_bridge.blood` | 3 refs (`pres_doc` / `ct_doc` touchpoints) | Update the 3 `XmlDoc` touchpoints to `ArenaDoc` in-place append; the direct XML slide writer stays untouched. |

---

## 3. New Benchmark Operation: `replace_text_all`

The current benchmark suite (`bench/run.py`) measures `edit_one_run` (1 run on slide 1) and `save` (1 run on slide 1 + save), which hides the catastrophic O(slides × elements) DOM clone storm on multi-slide edits. Adding `replace_text_all` directly exercises the arena DOM across all slides.

### 3.1 Operation Specification
- **Op name:** `replace_text_all`
- **Action:** Open `<deck>`, replace every occurrence of `"slide"` with `"deck"` across all slides (every text shape and table cell, preserving first-run formatting per paragraph), and save to `<out.pptx>`.
- **Match counts on corpus decks:**
  - `std_10`: 50 replacements (5 body paragraphs × 10 slides)
  - `std_100`: 500 replacements
  - `std_1000`: 5,000 replacements
  - `text_heavy_100`: 4,000 replacements (40 body paragraphs × 100 slides)
  - `mem_budget_1000x400mb`: 5,000 replacements (plus 400 MB untouched media passthrough)
- **Smoke check in `bench/run.py`:**
  - Verify `output_bytes > 0` and `slide_count_of(out_path) == expected_slides`.
  - Verify replacement actually occurred: inspect `ppt/slides/slide1.xml` in `out_path` via `zipfile` and assert `"deck 1"` is present and `"slide 1"` is absent.

### 3.2 Per-Tool Adapter Changes

1. **`blood-pptx` (`bench/run.py` + `cli/src/main.blood`):**
   - `cli/src/main.blood:418`: change `Presentation.open` → `Presentation.open_streaming` in `run_replace`.
   - `bench/run.py`: add `"replace_text_all"` to `OPS` and `SUPPORTED["blood-pptx"]`:
     ```python
     if op == "replace_text_all":
         return [bppt, "replace-text", deck_path, "--find", "slide", "--replace", "deck", "--out", out_path]
     ```
2. **`python-pptx` (`bench/adapters/python_pptx_bench.py`):**
   - Add `"replace_text_all"` to `SUPPORTED["python-pptx"]` and `mapping["replace_text_all"] = "replace_all"`.
   - Implement `replace_all` matching `blood-pptx`'s paragraph-level semantics (handles cross-run matches, preserves first run's formatting, covers both text frames and table cells):
     ```python
     def replace_in_tf(tf, find, repl):
         for para in tf.paragraphs:
             full = "".join(r.text for r in para.runs)
             if find in full:
                 new_text = full.replace(find, repl)
                 for idx, r in enumerate(para.runs):
                     r.text = new_text if idx == 0 else ""

     elif op == "replace_all":
         prs = Presentation(deck)
         for slide in prs.slides:
             for shape in slide.shapes:
                 if shape.has_text_frame:
                     replace_in_tf(shape.text_frame, "slide", "deck")
                 if shape.has_table:
                     for row in shape.table.rows:
                         for cell in row.cells:
                             replace_in_tf(cell.text_frame, "slide", "deck")
         prs.save(out)
     ```
3. **`apache-poi` (`bench/adapters/poi_bench/PoiBench.java`):**
   - Easy (~25 lines)! Add `"replace_text_all"` to `SUPPORTED["apache-poi"]` and `mapping["replace_text_all"] = "replace_all"`, with `out_path` passed as `args[2]`.
   - Walk `ss.getSlides()` → `XSLFTextShape` and `XSLFTable` cells → for each `XSLFTextParagraph`, concatenate `XSLFTextRun.getRawText()`, if it contains `"slide"`, set first run to `replaced` and remaining runs to `""`, then `ss.write(os)`.
4. **`pptxgenjs`:**
   - Marked `N/A` in `NA_REASON[("pptxgenjs", "replace_text_all")] = "pptxgenjs is write-only"`.

---

## 4. Milestones, Done Checks, Risks & Expected Gains

### 4.1 Milestones

| Milestone | Scope | Measurable Done Checks |
|---|---|---|
| **M0: Bench op + streaming `replace-text`** | Add `replace_text_all` to `bench/run.py`, `python_pptx_bench.py`, `PoiBench.java`. Switch `cli/src/main.blood:418` to `Presentation.open_streaming`. Record pre-arena baseline JSON (`bench/results/baseline-arena.json`). | `python3 bench/run.py --tag baseline-arena --only blood,python --ops edit_one_run,save,replace_text_all --decks std_10,std_100,std_1000,text_heavy_100,mem_budget_1000x400mb` passes all smoke checks. `mem_budget_1000x400mb` `replace_text_all` RSS drops from 826 MB → <35 MB immediately. |
| **M1: `src/xml_arena.blood` core + unit tests** | Implement `ArenaDoc`, typed `Ordinal` handles (`NodeId`, `AttrId`, `NameId`, `TextId`), `Span`, `TextRef`, `NameTable` (`index_of_slice`), single-pass `parse_part`, in-place tree/attr ops, and `to_bytes`. Add `src/xml_arena_tests.blood` covering BOM, entities, comments, CDATA, PIs, namespaces, `mc:AlternateContent`, attr quote preservation, and malformed XML errors. | `blood check && blood lint && blood test` 100% green. Round-trip of `tests/fixtures/python_pptx_deck.pptx` and `tests/fixtures/libreoffice_deck.pptx` slide XMLs preserves every unknown element, comment, namespace prefix, and `mc:AlternateContent` subtree. `@budget` test proves `ArenaDoc.parse_part` on a 10-paragraph slide does <150 allocs (0 per-node `Vec` allocs). |
| **M2: `replace_text_in` on `ArenaDoc`** | Port `Presentation.replace_text_in` (`src/extract.blood`) to `ArenaDoc` with in-place paragraph replacement and per-slide immediate flush+drop for uncached slides. | `blood test` passes all `extract_replace_tests.blood` (including cross-run replace and untouched-slide byte-identity). `blood profile --release --alloc` on `text_heavy_100 replace_text_all` drops from **3.12M allocs / 471.2 MiB → <150K allocs / <25 MiB** (>20× reduction). |
| **M3: `Presentation` + `Slide` + `Shape`/`Text`/`Table` edit path** | Migrate `SlideState.doc`, `pres_doc`, `ct_doc_cache` to `ArenaDoc`. Port `slide.blood`, `shape.blood`, `text.blood`, `table.blood`, `spec_bridge.blood` to `(doc: ArenaDoc, id: NodeId)` readers and `(mut doc: ArenaDoc, parent: NodeId)` builders. Free `ArenaDoc` in `flush` via `std.mem.replace(..., .None)`. | `blood check && blood lint && blood test` 100% green. `text_heavy_100 edit_one_run` drops from **64.5K allocs / 10.4 MiB → <6K allocs / <2 MiB** (>10× reduction). `tools/verify_interop.py` + `tools/verify_spec.py` pass with python-pptx and LibreOffice. |
| **M4: `opc.blood` + `props.blood` + `chart.blood` + retire clone DOM** | Port remaining `XmlDoc` callers (`opc_load_rels`, `ct_sets`, `CoreProperties`, `Chart`) to `ArenaDoc` (or SAX for `.rels`/`ct_sets`). Remove clone-heavy `with_child_*` and `FlatTok` paths from `src/xml_dom.blood` (or delete `xml_dom.blood` if no external tests require `XmlDoc`). | `grep -rn "clone<Buf_XmlNode>\|clone<Buf_XmlAttr>"` disappears completely from `blood profile --alloc` output. `python3 tools/check_no_external_deps.py` + `--self-test` pass. |
| **M5: Full bench + docs update** | Run full `bench/run.py --tag v0.3-arena` (including `replace_text_all` across blood, python-pptx, POI). Update `docs/MEMORY.md` (flip `std.arena.Arena` from "not adopted" to "adopted") and `bench/results/CHANGES.md`. | All 5 decks × 3 edit ops meet or beat expected gains below; `mem_budget_1000x400mb` peak RSS ≤ 20 MB on every op including `replace_text_all`. |

### 4.2 Risks & Mitigations

| Risk | Severity | Details & Mitigation |
|---|---|---|
| **Lossless serialization regressions (`mc:AlternateContent`, comments, namespaces, entities, attr quotes)** | High | Untouched attributes/text use `SourceRaw(Span)` and serialize verbatim; `Attr.quote` preserves `'` vs `"`; `decl` preserves the original `<?xml ...?>` PI; `prolog`/`epilog` preserve outside-root comments/PIs. **Mitigation:** Add golden round-trip tests on `python_pptx_deck.pptx`, `libreoffice_deck.pptx`, and a synthetic fixture containing `mc:AlternateContent` + `mc:Choice` + `mc:Fallback` + comments + CDATA + mixed namespace prefixes + `&amp;/&lt;/&quot;/&#xA;` entities; verify untouched parts remain SHA-256 byte-identical. |
| **Blood 0.0.28 borrow/closure friction with `Arena.update_at`** | Medium | `Arena.update_at` takes a second-class closure `\|mut T\| -> () fails E` (`ownership.md` rule 13, `traps.md:44`), and holding a `view Node` from `at_view` blocks mutating `doc.nodes` (`live_view`, rule 4). **Mitigation:** Because `Node` and `Attr` are small `Copy` structs (44B / 24B), reading `let n = doc.nodes.at(id)` copies 44 bytes on the stack with **zero heap allocation** and immediately releases the borrow on `doc.nodes`! Use `at(id)` for reads before mutating `doc`, and `at_view(id)` only in read-only walks; use `update_at` for single-field pointer updates. |
| **Deterministic output (byte-for-byte reproducibility)** | Medium | `NameTable.by_qname` is a `Map`, whose iteration order must never influence serialization. **Mitigation:** Serialization walks only the deterministic intrusive `first_child → next_sibling` and `first_attr → next` linked lists; `by_qname` is lookup-only. Verify two runs on the same input produce identical SHA-256 output `.pptx` files. |
| **`u32` span offset limit (4 GiB)** | Low | `Span { start: u32, len: u32 }` caps a single XML part at 4 GiB. `zip_options_big()` already caps `max_inflate_bytes` at 1 GiB (`src/opc.blood:145`), so `u32` can never overflow; check `data.len() <= 0xFFFF_FFFFu64` at `parse_part` entry and fail `PptxError.InvalidPart` if exceeded. |
| **Entity-encoded text in `replace_text_in`** | Medium | If a slide contains `<a:t>A &amp; B</a:t>` and caller replaces `"&"` with `"and"`, `SourceRaw` must be decoded before matching and written back as `OwnedDecoded` (so `to_bytes` escapes it properly). **Mitigation:** Paragraph text collector always decodes `SourceRaw` via `xml.decode` when `&` is present (`find_byte(slice, 0, len, '&') < len`), and fast-paths raw UTF-8 when `&` is absent. |
| **Double-parse of slide 1 in `bppt edit1`** | Low | `Slide.shapes(prs)` takes immutable `prs`, so `bppt edit1` parses slide 1 once to inspect shapes and once in `set_shape_text`. With `ArenaDoc`, parsing slide 1 on `text_heavy_100` drops from ~5 ms / 30K allocs to <0.3 ms / <100 allocs, making the second parse negligible (<5% of total time) without breaking `Slide.shapes`'s read-only signature. |

### 4.3 Expected Gains (Conservative Targets)

| Deck | Op | Baseline Wall (ms) | Target Wall (ms) | Baseline Allocs / Bytes | Target Allocs / Bytes | Baseline RSS | Target RSS |
|---|---|---:|---:|---|---|---:|---:|
| `std_10` | `edit_one_run` | 1.23 | ≤ 1.0 | 5.0K / 886 KiB | ≤ 1.5K / ≤ 300 KiB | 13.5 MB | ≤ 14 MB |
| `std_10` | `save` | 1.68 | ≤ 1.3 | 6.3K / 1.4 MiB | ≤ 2.0K / ≤ 600 KiB | 13.5 MB | ≤ 14 MB |
| `std_10` | `replace_text_all` | 3.12 | ≤ 1.8 | 21.6K / 3.9 MiB | ≤ 2.5K / ≤ 700 KiB | 13.5 MB | ≤ 14 MB |
| `std_100` | `replace_text_all` | 17.28 | ≤ 6.5 | 211.8K / 35.2 MiB | ≤ 18K / ≤ 5 MiB | 13.5 MB | ≤ 15 MB |
| `std_1000` | `edit_one_run` | 9.84 | ≤ 8.0 | 60.5K / 12.2 MiB | ≤ 45K / ≤ 9 MiB | 13.5 MB | ≤ 15 MB |
| `std_1000` | `save` | 22.95 | ≤ 18.0 | 99.5K / 21.2 MiB | ≤ 75K / ≤ 17 MiB | 13.5 MB | ≤ 16 MB |
| `std_1000` | `replace_text_all` | **169.05** | **≤ 45.0** (~3.8×) | **2.11M / 347.9 MiB** | **≤ 150K / ≤ 35 MiB** (~10–14×) | 24.5 MB | **≤ 17 MB** |
| `text_heavy_100` | `edit_one_run` | 5.91 | **≤ 2.2** (~2.7×) | **64.5K / 10.4 MiB** | **≤ 6K / ≤ 2.0 MiB** (~10×) | 13.5 MB | ≤ 15 MB |
| `text_heavy_100` | `save` | 7.82 | **≤ 3.5** (~2.2×) | **81.4K / 13.9 MiB** | **≤ 8K / ≤ 3.0 MiB** (~10×) | 13.5 MB | ≤ 15 MB |
| `text_heavy_100` | `replace_text_all` | **259.92** | **≤ 35.0** (~7.4×) | **3.12M / 471.2 MiB** | **≤ 120K / ≤ 25 MiB** (~20–25×) | 24.5 MB | **≤ 17 MB** |
| `mem_budget_1000x400mb` | `edit_one_run` | 11.07 | ≤ 9.0 | 61.4K / 12.9 MiB | ≤ 45K / ≤ 9.5 MiB | 13.5 MB | ≤ 16 MB |
| `mem_budget_1000x400mb` | `save` | 523.90 | ≤ 515.0 | 101.1K / 24.2 MiB | ≤ 78K / ≤ 19 MiB | 13.5 MB | ≤ 16 MB |
| `mem_budget_1000x400mb` | `replace_text_all` | **1,503.57** | **≤ 560.0** (~2.7×, I/O-bound) | **2.15M / 1,921.6 MiB** | **≤ 170K / ≤ 45 MiB** (~40×) | **826.1 MB** | **≤ 19 MB** (~43×) |

*(Note: on `mem_budget_1000x400mb`, ~500 ms of `save` and `replace_text_all` is raw 64 KiB disk-to-disk streaming of the 400 MB untouched media parts; CPU/DOM overhead drops from ~1,000 ms to ~45 ms.)*
