"""Start the service: `python run.py` (after `pip install -r requirements.txt`). Settings come from
environment variables or an optional .env file; with neither it starts with template wording only."""
import sys
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

if __name__ == "__main__":
    uvicorn.run("copilot.api:create_app", factory=True, host="127.0.0.1", port=8000)
