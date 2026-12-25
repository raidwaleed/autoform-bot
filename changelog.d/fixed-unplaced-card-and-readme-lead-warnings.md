- **Unplaced chapter cards and truncated README leads now warn.** `autoform
  check` and `autoform render` now warn once per chapter page when a list item
  links an unplaced card of that chapter (such as a numbered item, a wrapped
  label, extra words, or multiple links in one item), naming the lines and
  stating the placement rule. `autoform render` now also warns when
  `blueprint/README.md`'s lead holds text that the landing page leaves out, and
  the README and roadmap templates and `blueprint-format.md` state the rules
  (#908).
