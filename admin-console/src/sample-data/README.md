# Sample data

Everything the console shows that has no endpoint yet lives here, one module per feature, typed like the response
the backend will send. Nothing outside this folder holds made-up values.

To connect a feature, replace its `useSample(key, DATA)` with the request and its `update` calls with mutations,
then delete the constant. The plan is in `docs/superpowers/plans/2026-12-31-console-backend.md`.
