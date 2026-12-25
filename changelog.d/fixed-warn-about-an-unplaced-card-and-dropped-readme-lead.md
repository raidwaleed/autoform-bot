- **Unplaced statement cards and dropped README lead text.** `check` and
  `render` warn, once per chapter and naming the lines, when a list item links
  an unplaced statement or module catalog without being a standalone bullet
  item (`-`, `*` or `+`) on one line holding just the link, so its card lands
  under "Other statements" or "Module inventories". `render` warns when the root
  README's lead holds text after the first sentence, which the landing page
  leaves out. The blueprint and roadmap templates and `blueprint-format.md`
  state both rules plainly (#908).
