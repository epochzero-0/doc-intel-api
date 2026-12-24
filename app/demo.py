"""The public demo: no login, only the demo account's documents. The contract is docs/demo-api.md."""
from fastapi import APIRouter

router = APIRouter(tags=["demo"])
