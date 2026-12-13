# Flow simulator

Runs flows 1 to 4 against the demo APIs with folders standing in for Microsoft 365. See the repo README for usage.

```bash
python simulator/run_demo.py                       # in-process API
python simulator/run_demo.py --reject EN-2006      # partner rejects one invoice
python simulator/run_demo.py --base-url http://127.0.0.1:8000 --api-key local-dev-key
```

Sample emails are in `sample-inbox/`; outputs go to `output/` (git-ignored).
