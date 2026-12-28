- **Lake manifest `packagesDir` with leading or trailing slashes.** A Lake
  manifest that sets `packagesDir` to `"./deps"`, `"deps/"`, or
  `"./.lake/packages"` was refused as "not inside the project" because the
  relative-path check did not normalize directory components. The directory is
  now normalized before checking, accepting relative project subdirectories
  with leading `./` or trailing `/` (#650).
