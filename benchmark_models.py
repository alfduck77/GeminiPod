"""Optional, nonpublishing quality and latency benchmark on identical news evidence."""
import json
import logging
import os
from pathlib import Path
from research_pipeline import collect
from model_pipeline import generate_section

logging.basicConfig(level=logging.INFO)
articles,_=collect()
selection=[a for a in articles if a["category"]=="business"]
if not selection:
    raise RuntimeError("No business evidence available for benchmark")
results=[]
for provider in ("gemini","openai-compatible"):
    attempts=[]
    try:
        text,used,count=generate_section("business",selection,attempts,provider=provider)
        results.append({"provider":provider,"status":"passed","words":count,"sources":sorted(used),"attempts":attempts})
    except Exception as exc:
        results.append({"provider":provider,"status":"failed","error_type":type(exc).__name__,"attempts":attempts})
Path("benchmark-results.json").write_text(json.dumps(results,indent=2))
print(json.dumps(results,indent=2))
if not all(r["status"]=="passed" for r in results):
    raise SystemExit(1)
