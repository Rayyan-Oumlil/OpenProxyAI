# Contributing

Issues and pull requests are welcome.

OpenProxyAI is under the [Business Source License 1.1](LICENSE), and the SDKs in `sdk/` are under Apache-2.0.

By sending a contribution you confirm that you have the right to send it, and you give Rayyan Oumlil a
perpetual, worldwide, royalty-free, irrevocable right to use, change, sublicense and relicense it,
including under commercial terms, with a patent license for what your contribution needs. You keep
the copyright in your work.

## Running the backend tests

Run the tests you need locally and leave the full suite to CI. You need Docker, git and Python 3.9 or newer;
nothing is installed on your machine.

```
python scripts/run_backend_tests.py                                   # tests for what you changed since origin/main
python scripts/run_backend_tests.py tests/e2e/test_messages_e2e.py    # these paths, relative to backend/
python scripts/run_backend_tests.py tests/test_dlp_engine.py -- -x    # arguments after -- go to pytest
```

Each run starts its own Postgres and Redis with an empty database, applies the migrations, runs pytest in a
Python 3.11 container with the same settings as CI, and removes the containers. It publishes no ports, so it
does not clash with your own services or with another run.

- The first run builds the dependency image, which takes several minutes. Later runs reuse it until
  `backend/requirements.txt` changes; `--rebuild` installs everything again.
- The run works on a copy of your files, ignored ones (such as `.env`) left out.
- Without paths, it picks changed test files and the tests that import a changed module directly. It does not
  follow indirect imports, so a pass here does not replace CI. `--list` shows the choice without running it.
- A test that hangs for 120 seconds prints its stack and ends the run.
- If the script itself is killed, its containers remove themselves after two hours.
