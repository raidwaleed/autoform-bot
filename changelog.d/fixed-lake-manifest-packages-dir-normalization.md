- **Lake manifest `packagesDir` accepts relative prefixes and trailing slashes.**
  `packagesDir` paths such as `"./deps"` or `"deps/"` are now normalized rather
  than rejected as outside the project (#650).
