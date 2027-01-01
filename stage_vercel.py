"""Create a minimal deploy directory. Never copy .env, local enrollment or model files."""
from pathlib import Path
import json
import shutil
import tomllib

from app import model
import packed_search

root = Path(__file__).resolve().parent
out = root / ".pilot"
out.mkdir(exist_ok=True)
(out/".vercelignore").write_text("**/__pycache__/**\n*.pyc\n.env*\n**/.env*\ndata/enrollment.json\nnode_modules/\n.next/\n")
for filename in ("packed_search.py","hybrid.py","streaming.py","assistant_ai.py","database.py","deadlines.py","identity.py","handbook.py","answers.py","app.py","web/google.json","data/handbook.json"):
    (out/filename).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root/filename, out/filename)
packed_search.build(model(), out/"data/search.json")
for filename in ("google.json","package.json","package-lock.json"):
    shutil.copyfile(root/"web"/filename, out/filename)
for path in (root/"web/app").rglob("*"):
    if path.suffix in {".js",".mjs",".css"}:
        target = out/path.relative_to(root/"web")
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(path,target)
(out/"api").mkdir(exist_ok=True)
(out/"api/index.py").write_text('from fastapi import FastAPI\nfrom app import app as service\napp = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)\napp.mount("/service", service)\n')
packages = {p["name"]:p["version"] for p in tomllib.loads((root/"uv.lock").read_text())["package"]}
(out/"requirements.txt").write_text(f'psycopg[binary]=={packages["psycopg"]}\nrequests=={packages["requests"]}\nfastapi=={packages["fastapi"]}\ngoogle-auth[requests]=={packages["google-auth"]}\n')
(out/"vercel.json").write_text(json.dumps({
    "framework":"nextjs",
    "rewrites":[{"source":"/service/:path*","destination":"/api/index"}],
    "functions":{"api/index.py":{"includeFiles":"{data/handbook.json,data/search.json,packed_search.py,web/google.json,app.py,identity.py,answers.py,handbook.py,assistant_ai.py,hybrid.py,streaming.py,database.py,deadlines.py}"}}
},indent=2))
print("Prepared .pilot for Vercel")
