# Publishing the SDKs

Both packages are named `openproxy-ai`. Until they are published, the documentation installs them from GitHub.

## Python (PyPI), once

1. Create a PyPI account and turn on two-factor authentication.
2. Account settings, "Publishing", "Add a new pending publisher": project `openproxy-ai`, owner `Rayyan-Oumlil`, repository `OpenProxyAI`, workflow `publish-sdks.yml`, environment `pypi`.
3. GitHub, Actions, "Publish SDKs", "Run workflow", choose `python`.

## TypeScript (npm), once

npm can only trust a workflow for a package that already exists, so the first version is published from your computer:

1. Create an npm account and turn on two-factor authentication.
2. Run:

```bash
cd sdk/typescript
npm ci
npm login
npm publish --access public
```

3. On npmjs.com, open the package settings, "Trusted publisher", GitHub Actions: owner `Rayyan-Oumlil`, repository `OpenProxyAI`, workflow `publish-sdks.yml`, environment `npm`.

## Later versions

Raise the version (`sdk/python/pyproject.toml` and `__version__`, or `sdk/typescript/package.json` with its lock file), push to `main`, then run "Publish SDKs" for that package.

## After the first publish

Change the install lines in `docs-site/docs/integrations/` and `sdk/python/README.md` to `pip install openproxy-ai` and `npm install openproxy-ai`.
