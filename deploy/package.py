from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import importlib.metadata as md
import hashlib
import io

files=["main.py","config.py","worker.py","gateway.py","handlers/general_handlers.py",
       "handlers/tarot_handlers.py","handlers/fortune_handlers.py","handlers/common.py",
       "services/tarot_service.py","services/openai_service.py","services/storage.py"]
dependencies=["python-telegram-bot","httpx","httpcore","certifi","h11","idna","anyio","typing_extensions","python-dotenv","tzdata"]
def package():
    buf=io.BytesIO()
    with ZipFile(buf, "w", compression=ZIP_DEFLATED) as z:
        for file in files:
            code=Path(file).read_bytes()
            compile(code,file,"exec")
            z.writestr(file,code)
        for name in dependencies:
            dist=md.distribution(name)
            for f in dist.files:
                if '..' in f.parts or '__pycache__' in f.parts or f.suffix in ('.pyc','.exe','.pyd'):
                    continue
                if name=="tzdata" and str(f)!="tzdata/zoneinfo/Europe/Istanbul" and f.name!="__init__.py":
                    continue
                if name!='tzdata' and f.suffix not in ('.py','.pem') and f.name!='METADATA':
                    continue
                z.writestr(str(f),dist.locate_file(f).read_bytes())
    return buf.getvalue()

if __name__=="__main__":
    data=package()
    Path(".build").mkdir(exist_ok=True)
    Path(".build/bot.zip").write_bytes(data)
    print("Package",len(data),hashlib.sha256(data).hexdigest())
