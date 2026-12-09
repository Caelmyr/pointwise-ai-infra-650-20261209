"""Drive a complete captured command sequence through the live desk."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from residualdesk.exports.capture import audit_cli

if __name__ == '__main__':
    raise SystemExit(audit_cli())
