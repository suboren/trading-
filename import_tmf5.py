"""Convert existing TMF UI's exported 5 minute OHLCV CSV, without creating any new bars.
All calendar/contract metadata must be supplied by operator, then canonical loader verifies completeness.
"""
import argparse,csv,io,json
from pathlib import Path
from quantlab.data import FIELDS,digest,load
def convert(src,out,trade_date,session,contract,start,end,activation,expiry):
    out=Path(out)
    with open(src,encoding="utf-8-sig",newline="") as f:
        rows=csv.DictReader(f)
        if rows.fieldnames!=["time","open","high","low","close","volume"]:raise ValueError("expected existing TMF export header")
        stream=io.StringIO(newline="");writer=csv.writer(stream);writer.writerow(FIELDS)
        for r in rows:
            if None in r or None in r.values():raise ValueError("malformed CSV")
            writer.writerow([r["time"],trade_date,session,contract,*[r[k] for k in ("open","high","low","close","volume")]])
    raw=stream.getvalue().encode()
    m=dict(schema="tmf-bars-v1",bar_minutes=5,source_kind="historical_unverified",source="Existing TMF K-bar export; session/calendar supplied by operator; provenance unverified",contract=contract,activation=activation,expiry=expiry,csv_sha256=digest(raw),windows=[dict(trade_date=trade_date,session=session,start=start,end=end)])
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        a=Path(tmp)/"bars.csv";b=Path(tmp)/"manifest.json";a.write_bytes(raw);b.write_text(json.dumps(m,ensure_ascii=False));load(a,b)
    out.mkdir(parents=True,exist_ok=False);(out/"bars.csv").write_bytes(raw);(out/"manifest.json").write_text(json.dumps(m,ensure_ascii=False,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source");p.add_argument("out")
    for k in ("trade_date","session","contract","start","end","activation","expiry"):p.add_argument("--"+k.replace("_","-"),required=True)
    a=p.parse_args();convert(a.source,a.out,a.trade_date,a.session,a.contract,a.start,a.end,a.activation,a.expiry)
