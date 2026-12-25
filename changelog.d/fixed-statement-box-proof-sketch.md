- **Statement box proof sketches**: `autoform render` now ends the italicized
  `.bp-thmcontent` box before the first top-level `**Proof.**` or
  `**Proof sketch.**` paragraph (when a claim precedes it), displaying the
  proof sketch upright below the card's Lean blocks while keeping the full span
  unchanged for `article_parts`, `statement_and_notes`, audit, review hashes,
  and search (#908).
