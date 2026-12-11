# Application Release Version

`pyproject.toml` owns the application version. Stable releases use
`YYYY.M.D.N`, where the date is the UTC release date and `N` starts at one for
releases on that date. The CLI, OpenAPI, version-info API, and release update
check use the same value and ordering contract. `package.json` keeps the pinned
package manager but does not define an application version.
