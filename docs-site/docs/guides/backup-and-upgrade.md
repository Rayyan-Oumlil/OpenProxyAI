---
title: Back up, restore and upgrade
description: Protect a Kubernetes install made with the Helm chart, move it to a new version and bring it back after a failure.
---

# Back up, restore and upgrade

This page is for an install made with the [Helm chart](/guides/deployment). The chart does not run Postgres or Redis for you: you give it their addresses in a Secret.

## What you must keep

| What | Why |
|---|---|
| The database | Accounts, keys, policies, budgets, request logs and audit logs. |
| `SECRET_KEY` | Provider keys and single sign-on secrets are encrypted with it. A database without it cannot use them. |

Redis is not backed up. It holds caches, rate-limit windows, sign-in state and the running daily spend counters, so those counters start again from zero if Redis is lost. ClickHouse, if you use it, needs its own backup.

## Back up

```sh
KUBECTL="kubectl -n openproxy" sh scripts/helm_backup.sh openproxy-secrets ./backup-folder
```

The script starts a short-lived pod in your namespace that reads the same Secret as the gateway, copies the database out with `pg_dump`, reads the copy back to make sure it is complete, and removes the pod. The folder holds:

- `database.dump`
- `secret.env`, your Secret **in clear text**: store it apart from the dump, where only operators can read it
- `REVISION`, the database schema version

The database user needs to be a superuser or have `BYPASSRLS`, because every table enforces row-level security. The script stops if it does not, instead of writing a partial backup. If your Postgres is newer than 16, set `PG_IMAGE` to a matching image.

A managed database's own snapshots also work. Keep `SECRET_KEY` with them.

## Restore

1. Create an **empty** database.
2. Create the Secret with `DATABASE_URL` pointing at it and the `SECRET_KEY` from `secret.env`.
3. Restore, then install the chart at the version you backed up, or a newer one.

```sh
kubectl -n openproxy create secret generic openproxy-secrets --from-env-file=./backup-folder/secret.env
```

Edit `DATABASE_URL` in `secret.env` before that command if the database has a new address.

```sh
KUBECTL="kubectl -n openproxy" sh scripts/helm_restore.sh openproxy-secrets ./backup-folder
```

The restore refuses a database that already has tables, and a `SECRET_KEY` that differs from the backup's.

## Upgrade

1. Back up.
2. Upgrade the release to the new image tag.

```sh
helm upgrade openproxy deploy/helm/openproxy/ --reuse-values --set image.tag=NEW_TAG --wait
```

An init container applies the database migrations before each new pod starts. Old pods keep serving until the new ones are ready.

## Go back to the previous version

Migrations are not undone by `helm rollback`: the older image does not know the newer schema, and its migration step fails. To go back, restore the backup you took before the upgrade into an empty database, point the Secret at it, and install the old image tag. Requests logged after the backup are not in it.

## How this was tested

`scripts/helm_test.sh` runs a single-node Kubernetes inside Docker, installs an older version, adds an account, a provider key and an API key, backs up, upgrades, restores into an empty database and upgrades again. After each step it signs in, calls a model with the same API key and reads the request log. It was not run on a managed cluster or a managed database.
