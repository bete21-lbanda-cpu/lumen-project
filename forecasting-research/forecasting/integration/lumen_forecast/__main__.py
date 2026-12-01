"""CLI entry point for historical files or JSON payloads."""
from pathlib import Path
import argparse
import json
import sys
from .adapter import ForecastAdapter
from .engine import ForecastInputError,ArtifactIntegrityError,HORIZONS
def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--history',type=Path)
    g.add_argument('--request',type=Path)
    p.add_argument('--issue',help='Exact archived source clock issue for CSV mode')
    p.add_argument('--horizon',action='append',choices=HORIZONS)
    p.add_argument('--config',type=Path)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    if a.request and (a.issue or a.horizon):
        p.error('Specify horizons in the JSON request and issue as its final timestamp')
    try:
        adapter=ForecastAdapter(config=a.config)
        if a.request:
            result=adapter.forecast_payload(json.loads(a.request.read_text(encoding='utf-8-sig')))
        else:
            result=adapter.forecast_csv(a.history,issue=a.issue,horizons=a.horizon or tuple(HORIZONS))
        payload=json.dumps(result,allow_nan=False,ensure_ascii=False)
        if a.output:
            with a.output.open('x',encoding='utf-8') as f:
                f.write(payload+'\n')
        else:
            print(payload)
    except (ForecastInputError,ArtifactIntegrityError,OSError,ValueError) as exc:
        print(str(exc),file=sys.stderr)
        return 1
    return 0
if __name__=='__main__':
    raise SystemExit(main())

