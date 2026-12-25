"""Registro opcional en Matugen. No ejecuta la generación del tema."""
import os, sys, json, tomllib, shutil, datetime
from pathlib import Path
root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")
config = Path(sys.argv[1]).expanduser() if len(sys.argv)>1 else root/"matugen/config.toml"
config = config.resolve()
if not config.is_file():
    sys.exit("Indica la ruta de tu config.toml de Matugen como primer argumento.")
dest = root/"vein-files"
template = dest/"colors.tpl"
colors = dest/"colors"
src = Path(__file__).with_name("vein-colors.tpl").read_bytes()
old = config.read_bytes()
data = tomllib.loads(old.decode())
entry = {"input_path": str(template), "output_path": str(colors)}
existing = data.get("templates",{}).get("vein_files")
if existing is not None and existing != entry:
    sys.exit("Existe otra plantilla vein_files. No se hicieron cambios.")
if template.exists() and template.read_bytes()!=src:
    sys.exit("Ya existe una plantilla diferente. No se hicieron cambios.")
if existing is None and colors.exists():
    sys.exit("El archivo de destino ya existe. Revisa la configuración.")
extra = "\n[templates.vein_files]\n"+"".join(f"{k} = {json.dumps(v,ensure_ascii=False)}\n" for k,v in entry.items())
if existing is None:
    tomllib.loads(old.decode()+extra)
dest.mkdir(parents=True,exist_ok=True)
if not template.exists():
    with template.open("xb") as f: f.write(src)
if existing is None:
    backup = config.with_name(config.name+".vein-"+datetime.datetime.now().strftime("%Y%m%d%H%M%S%f")+".bak")
    shutil.copy2(config,backup)
    if config.read_bytes()!=old: sys.exit("Cambió la configuración. Vuelve a revisar el archivo.")
    with config.open("ab") as f: f.write(extra.encode())
    print("Respaldo",backup)
print("Plantilla registrada. Genera tu tema habitual y pulsa Recargar en Vein Files.")
