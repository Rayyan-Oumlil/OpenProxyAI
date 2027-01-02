---
title: Install without internet
description: Put the gateway, the console and a local model on a machine that has no internet connection.
---

# Install without internet

You build one folder on a machine that has internet, carry it to the disconnected machine, and run one script there. The gateway, the console, Postgres, Redis and a local model then run with no route out.

Both machines need Docker with the Compose plugin, and the same processor architecture. The machine you build on also needs the repository.

## 1. Build the bundle

```sh
sh scripts/offline_bundle.sh ./openproxyai-offline smollm:135m
```

The second argument is any model name from the Ollama library. `smollm:135m` is very small: it proves the install works, but its answers are poor. Pick a larger model for real use, and check its licence first.

If people will open the console from other machines, say where the gateway will be reached, because the console is built with that address:

```sh
API_URL=http://gateway.internal:8000 sh scripts/offline_bundle.sh ./openproxyai-offline
```

The folder holds the container images, the model, the Compose file and the install script.

## 2. Install it

Copy the whole folder to the disconnected machine, then run inside it:

```sh
LICENSE_KEY=your-license-key sh offline_install.sh
```

When other machines will use it, add `API_URL` (the same value as above) and `CONSOLE_URL`:

```sh
LICENSE_KEY=your-license-key API_URL=http://gateway.internal:8000 CONSOLE_URL=http://gateway.internal:5173 sh offline_install.sh
```

The first run writes `.env` with new secrets. Keep a copy somewhere safe: without `SECRET_KEY`, the provider keys stored in the database cannot be read.

The console is on port 5173 and the API on port 8000. Change them with `CONSOLE_PORT` and `API_PORT`.

## 3. Connect the local model

Create the first account in the console, then add a provider key:

| Field | Value |
|---|---|
| Provider | `openai` (Ollama answers in the same format) |
| API base | `http://model:11434/v1` |
| Key | any text, Ollama does not check it |
| Internal | yes |

Call it with the model name `openai/` followed by the model you bundled, for example `openai/smollm:135m`.

## What is cut off

The gateway, console, database, Redis and model containers are on an internal Docker network with no route to the outside. One more container, `edge`, publishes the two ports and passes requests in. It runs plain nginx with the configuration file in the folder.

The stack does not add TLS. Put your own reverse proxy in front before other machines use it.

## Update

Build a new bundle, copy it over the old folder (keep `.env`), and run `sh offline_install.sh` again. Migrations run before the new version starts. Back up the database first.

## How this was tested

`scripts/offline_test.sh` builds the bundle, removes the images from Docker, installs from the bundle without pulling, then checks that the containers cannot open an outside connection or resolve an outside name, and that the local model answers through the gateway, plain and streamed. It was run on one machine with the network of the containers cut, not on a physically disconnected one.
