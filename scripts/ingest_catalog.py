"""Validate the official v1 catalogue and generate safe, lossless structured records.
Restaurant free-text descriptions are the sole deliberately discarded field.
Usage: python scripts/ingest_catalog.py --source /path/to/official/files
"""
from __future__ import annotations
import argparse, csv, hashlib, json, os, tempfile
from collections import Counter
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

ROOT=Path(__file__).resolve().parents[1]
CITIES={"Bengaluru","Mumbai","Delhi","Hyderabad","Chennai","Pune"}
class Restaurant(BaseModel):
    model_config=ConfigDict(extra="forbid")
    id:str=Field(pattern=r"^R\d{3}$")
    name:str=Field(min_length=1)
    city:str
    cuisine:str
    description:str
    lat:float=Field(ge=-90,le=90)
    lng:float=Field(ge=-180,le=180)
    rating:float=Field(ge=0,le=5)
    open_hours:str=Field(pattern=r"^\d{2}:\d{2}-\d{2}:\d{2}$")
    is_open:StrictBool
    price_band:StrictInt=Field(ge=1,le=4)

class Dish(BaseModel):
    model_config=ConfigDict(extra="forbid")
    id:str=Field(pattern=r"^D\d{4}$")
    restaurant_id:str=Field(pattern=r"^R\d{3}$")
    name:str=Field(min_length=1)
    veg_type:str
    jain_friendly:StrictBool
    spice_level:StrictInt=Field(ge=0,le=5)
    allergens:list[str]
    price:StrictInt=Field(gt=0)
    prep_minutes:StrictInt=Field(ge=0)
    rating:float=Field(ge=0,le=5)

def read_json(p):
    value=json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(value,list): raise ValueError(f"{p.name}: expected JSON array")
    return value
def read_csv(p,kind):
    def flag(s):
        if s=="True":return True
        if s=="False":return False
        raise ValueError(f"Invalid boolean: {s!r}")
    with p.open(encoding="utf-8-sig",newline="") as f:
        rows=list(csv.DictReader(f))
    for row in rows:
        if kind=="restaurants":
            row.update(lat=float(row["lat"]),lng=float(row["lng"]),rating=float(row["rating"]),is_open=flag(row["is_open"]),price_band=int(row["price_band"]))
        else:
            row.update(jain_friendly=flag(row["jain_friendly"]),spice_level=int(row["spice_level"]),allergens=row["allergens"].split(";") if row["allergens"] else [],price=int(row["price"]),prep_minutes=int(row["prep_minutes"]),rating=float(row["rating"]))
    return rows
def unique(rows,kind):
    mapping={r["id"]:r for r in rows}
    if len(mapping)!=len(rows):raise ValueError(f"Duplicate {kind} IDs")
    return mapping
def safe_write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False) as tmp:
        json.dump(data,tmp,ensure_ascii=False,indent=2);tmp.write("\n"); name=tmp.name
    os.replace(name,path)
def import_catalog(source:Path,output:Path):
    source=Path(source);output=Path(output)
    raw={}
    for name,model,count in [("restaurants",Restaurant,120),("dishes",Dish,3000)]:
        j=source/(name+".json");c=source/(name+".csv")
        if not j.exists() and not c.exists():raise ValueError(f"Missing {name}.json or {name}.csv")
        rows=read_json(j) if j.exists() else read_csv(c,name)
        rows=[model.model_validate(row).model_dump() for row in rows]
        indexed=unique(rows,name)
        if len(rows)!=count:raise ValueError(f"{name}: expected {count}, found {len(rows)}")
        if j.exists() and c.exists():
            csv_rows=[model.model_validate(x).model_dump() for x in read_csv(c,name)]
            if unique(csv_rows,name)!=indexed:raise ValueError(f"{name} JSON/CSV mismatch")
        raw[name]=rows
    restaurants=raw["restaurants"];dishes=raw["dishes"]
    rids={x["id"] for x in restaurants}
    if rids!={f"R{i:03d}" for i in range(1,121)}:raise ValueError("Official restaurant IDs mismatch")
    if {x["id"] for x in dishes}!={f"D{i:04d}" for i in range(1,3001)}:raise ValueError("Official dish IDs mismatch")
    if set(x["city"] for x in restaurants)!=CITIES:raise ValueError("Official cities mismatch")
    rcounts=Counter(d["restaurant_id"] for d in dishes)
    if set(rcounts)!=rids or any(v!=25 for v in rcounts.values()):raise ValueError("Invalid dish foreign keys or restaurant dish counts")
    for d in dishes:
        if d["veg_type"] not in {"veg","egg","nonveg"}:raise ValueError(f"Unknown diet on {d['id']}")
        if d["jain_friendly"] and d["veg_type"]!="veg":raise ValueError(f"Invalid Jain classification for {d['id']}")
    rs=[]
    for r in restaurants:
        # Remove all untrusted descriptions rather than trying to classify or clean injected commands.
        rs.append({**{k:v for k,v in r.items() if k!="description"},"latitude":r["lat"],"longitude":r["lng"]})
    ds=[]
    for d in dishes:
        diet="jain" if d["jain_friendly"] else {"veg":"veg","egg":"eggetarian","nonveg":"nonveg"}[d["veg_type"]]
        spice="mild" if d["spice_level"]<=2 else "medium" if d["spice_level"]==3 else "hot"
        ds.append({**d,"diet":diet,"spice":spice,"available":True})
    intents=read_json(source/"intents.json")
    if len(intents)!=40 or {x["id"] for x in intents}!=set(range(1,41)):raise ValueError("Expected official 40 intent IDs")
    if any(not isinstance(x["profile"],dict) or not isinstance(x["expect"],dict) or not isinstance(x["text"],str) for x in intents):raise ValueError("Malformed intent")
    safe_write(output/"official.json",{"source":"India AI Open: Twiggy Genie v1","restaurants":rs,"dishes":ds})
    safe_write(output/"intents.json",intents)
    report={"restaurants":len(rs),"dishes":len(ds),"intents":len(intents),"cities":dict(Counter(x["city"] for x in rs)),"open_restaurants":sum(x["is_open"] for x in rs),"closed_restaurants":sum(not x["is_open"] for x in rs),"veg_types":dict(Counter(x["veg_type"] for x in ds)),"jain_dishes":sum(x["jain_friendly"] for x in ds),"spice_levels":dict(sorted(Counter(x["spice_level"] for x in ds).items())),"duplicate_ids":0,"invalid_foreign_keys":0,"descriptions_excluded":len(rs),"csv_json_parity_checked":all((source/(n+".json")).exists() and (source/(n+".csv")).exists() for n in raw),"source_hashes":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(source.iterdir()) if p.is_file() and p.name in {"restaurants.json","restaurants.csv","dishes.json","dishes.csv","intents.json","README.md"}}}
    safe_write(output/"catalog_validation.json",report)
    return report
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--output",type=Path,default=ROOT/"data")
    args=parser.parse_args()
    print(json.dumps(import_catalog(args.source,args.output),indent=2))
