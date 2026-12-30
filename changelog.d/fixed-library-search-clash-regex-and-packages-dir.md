- **Library indexing handles primed identifiers in duplicate error clashes and normalizes lakefile packagesDir paths.**
  The duplicate definition clash regex in `autoform_cli/library/generate.py` now matches Lean primed names like `Foo.bar'`,
  and `autoform_cli/library/locate.py` normalizes `packagesDir` values such as `./deps` or `deps/` (#650).
