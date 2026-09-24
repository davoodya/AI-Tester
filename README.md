# AI Tester

The `ai_tester.db` file is a **credential-bearing file**. It stores the API key alongside run history so
`--last` and row replay can work without re-entering credentials. Treat it exactly like a private
key: keep it out of version control, do not upload or share it, and delete or rotate it if exposed.
The default store is created with owner-only `0600` permissions and is ignored by Git.

GUI dependencies are optional for the CLI. Install them with:

```text
uv pip install --python .venv/bin/python -r requirements-gui.txt
python -m ai_tester
```

Running without CLI arguments opens the GUI; supplying arguments keeps the CLI behaviour.
Use the CLI for a run:

```text
python -m ai_tester -t 1 -u https://provider.example/v1 -k SECRET -m model -M "hello"
```

Useful history/model commands:

```text
python -m ai_tester -t 2 -u https://provider.example -k SECRET --models-only
python -m ai_tester --last
```

`--models-only` performs a provider model listing and sends no chat request. Normal runs perform a
best-effort pre-flight model check and warn when a requested model is not served; listing failure
does not block the chat test.
