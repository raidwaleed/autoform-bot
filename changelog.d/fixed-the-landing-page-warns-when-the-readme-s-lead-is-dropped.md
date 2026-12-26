- **Warn when the landing page drops README lead text.** On a project that tracks
  Lean, the landing page hero shows only the first sentence of the README's lead
  and leaves the rest out. The README template now asks for one sentence instead
  of a sentence or two, and `render` warns when the README's lead holds text the
  landing page leaves out (#908).
