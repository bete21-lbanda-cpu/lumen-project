"""Check exact repeated nonzero blocks in development data; leave FY2025 untouched."""
from pathlib import Path
import json,zipfile
import numpy as np
from lxml import etree
from data_pipeline import ForecastData
ROOT=Path(__file__).resolve().parent

def main():
    d=ForecastData("2023-11-01","2024-05-01","cv",True)
    report={"scope":"Development observations before 2024-05-01 only; FY2025 not audited or scored","lags":[]}
    for lag in [96,672]:
        a,b=d.raw[lag:],d.raw[:-lag]
        mask=np.isfinite(a)&np.isfinite(b)&(np.abs(a)>.01)&(np.abs(b)>.01)
        exact=(a==b)&mask;blocks=[]
        for j in range(31):
            edge=np.diff(np.r_[False,exact[:,j],False].astype(np.int8))
            starts=np.flatnonzero(edge==1);stops=np.flatnonzero(edge==-1)
            for start,stop in zip(starts,stops):
                if stop-start>=16:blocks.append({"station":d.names[j],"start":str(d.dates[lag+start]),
                    "end":str(d.dates[lag+stop-1]),"consecutive_steps":int(stop-start),"hours":float((stop-start)/4)})
        report["lags"].append({"lag_steps":lag,"comparable_nonzero_pairs":int(mask.sum()),
            "exact_nonzero_pairs":int(exact.sum()),"exact_percent":float(100*exact.sum()/mask.sum()),
            "blocks_at_least_four_hours":len(blocks),"longest_blocks":sorted(blocks,key=lambda x:x["consecutive_steps"],reverse=True)[:10]})
    example=d.dates.get_indexer(["2022-11-07 11:00"])[0]
    indices=[example+i for i in range(1,5)]+[example+i-672 for i in range(1,5)]
    indices.extend(d.dates.get_indexer(["2022-11-22 00:15","2022-11-23 00:15","2022-12-29 00:00","2022-12-30 00:00"]).tolist())
    want={int(d.ticks[i]):i for i in indices};found=[]
    source=Path(r"C:\Users\Admin\Desktop\BETE_2ndSEM\FYP\FY2020_2025COMBINED_V2.xlsx")
    ns="{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    def column_index(ref):
        number=0
        for letter in ref:
            if not letter.isalpha():break
            number=number*26+ord(letter)-64
        return number-1
    with zipfile.ZipFile(source) as archive:
        with archive.open("xl/worksheets/sheet1.xml") as stream:
            for event,row in etree.iterparse(stream,events=("end",),tag=ns+"row"):
                cells=row.findall(ns+"c")
                if cells and cells[0].get("r","").startswith("A"):
                    element=cells[0].find(ns+"v")
                    if element is not None and element.text:
                        try:tick=int(round(float(element.text)*96))
                        except ValueError:tick=-1
                        if tick in want:
                            values=np.full(31,np.nan)
                            for cell in cells[1:]:
                                col=column_index(cell.get("r",""))-1
                                raw=cell.find(ns+"v")
                                if 0<=col<31 and raw is not None and raw.text:values[col]=float(raw.text)
                            i=want[tick]
                            np.testing.assert_allclose(values,d.raw[i],rtol=0,atol=0,equal_nan=True)
                            found.append({"timestamp":str(d.dates[i]),"source_row":row.get("r"),
                                "station_values_matched":31,"Auburn_MW":float(values[0])})
                        if len(found)==len(want):break
                row.clear()
                while row.getprevious() is not None:del row.getparent()[0]
    assert len(found)==len(want),len(found)
    report["source_workbook_spot_checks"]=found
    report["interpretation"]="Exact repeated nonzero daily/weekly blocks occur in development data. Source-row spot checks match all 31 cached station values, including dates in the long repeated block. The cause is unconfirmed; ask the data owner whether readings were copied or estimated. Repetitions may make validation optimistic. No observations were removed or changed."
    out=ROOT/"runs"/"fivefold_cv_v1"/"data_repeat_audit.json"
    out.write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps({"source_rows_checked":len(found),"station_cells_matched":len(found)*31,
        "daily_exact_percent":report["lags"][0]["exact_percent"],"weekly_exact_percent":report["lags"][1]["exact_percent"],"output":str(out)}),flush=True)

if __name__=="__main__":main()
