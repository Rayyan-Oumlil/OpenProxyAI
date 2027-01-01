---
title: Knowledge search
description: How assistants find passages in your documents, which files they read, and who may be quoted what.
---

# Knowledge search

An assistant answers from the documents you give it. It looks for the passages that match the question, puts at most four of them in front of the model, and names the documents they came from.

## Files

Text, Markdown and CSV files up to 1 MB, and PDF and Word (`.docx`) files up to 10 MB. Scanned pages are pictures, not text: there is no character recognition, and a file with no text in it is refused.

Every file is checked before it is kept. One that a data protection rule blocks, or that carries instructions aimed at the model, is not added. What a masking rule finds is replaced in what is stored.

## Search by words and by meaning

Without any setup, search is by the words of the question.

With embeddings on, it is also by meaning, so a question finds a passage that says the same thing differently. The two results are merged. The model that turns text into vectors runs inside the gateway process: **no document and no question is sent to an embedding service.**

| Setting | Default | Meaning |
|---|---|---|
| `EMBEDDINGS_ENABLED` | `false` | Turns search by meaning on |
| `EMBEDDINGS_MODEL` | `small-en` | `small-en` (English) or `multilingual` |
| `EMBEDDINGS_CACHE_DIR` | | Where the model files are kept |
| `EMBEDDINGS_THREADS` | `2` | Processor threads the model may use |

### Install

The library is optional. With Docker, build with it:

```bash
docker build --build-arg INSTALL_EMBEDDINGS=true -t openproxyai-api backend
```

For the multilingual model, add `--build-arg EMBEDDINGS_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` and set `EMBEDDINGS_MODEL=multilingual`.

Without Docker: `pip install -r requirements-embeddings.txt`. The model is downloaded on first use; with `AIRGAP_MODE=true` nothing is downloaded, so put the files in `EMBEDDINGS_CACHE_DIR` beforehand.

### Memory

Measured peak memory of one process holding the model, on Linux:

| Model | Peak memory | Extra over a plain gateway |
|---|---|---|
| `small-en` | about 420 MB | plan for 400 MB more |
| `multilingual` | about 730 MB | plan for 700 MB more |

Raise the container's memory limit before turning it on. Passages are given their vectors by a background job after the upload, so a new document is found by its words first. The assistant page says how many are still waiting.

## Who may be quoted a document

Each document is for everyone who can use the assistant, or only for the teams you name. A passage from a restricted document is never fetched for anyone outside those teams, including an admin who is not in them. A change applies at once, without publishing. A new copy of a file keeps the readers it had unless you choose others.

## Catching reworded copies

A [protected documents rule](/core-concepts/policies-and-guardrails) recognises copied wording. With **Also catch reworded copies** it also recognises a passage somebody put in their own words. It needs embeddings.

- Turn it on before you upload: the document's text is never kept, so only files uploaded while it is on are covered. The rule says how many are.
- Each window of one or two sentences in a prompt is compared with the document's. Only vectors are stored.
- It applies to **prompts**. Answers are still checked for copied wording.
- It is a likeness, not a proof. It misses some rewordings, and it can match other text on the same subject. Start with **Record** or **Warn**, look at what it catches, then choose **Block**. The `threshold` field of the rule (0.5 to 0.99) sets how close counts; the default is 0.72 for `small-en` and 0.65 for `multilingual`.
- When a prompt cannot be checked (embeddings turned off, a different model than the one that made the vectors, or more than about 6,000 words), the rule counts it as a match. A blocking rule then blocks.
