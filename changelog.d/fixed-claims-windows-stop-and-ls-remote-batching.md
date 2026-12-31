- **Claims on Windows: process cleanup and batch listings.** When stopping a
  claim command on Windows, `_stop` now ensures `process.kill()` runs even if
  `taskkill` times out or fails. In `_remote_oids`, target refs are now
  queried in batches of 100 rather than passing all refs on a single
  command line, preventing failures when hundreds of affected keys exceed the
  Windows 32,767-character command line limit (#667).
