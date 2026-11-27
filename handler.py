# Trabajador de RunPod para pulir videos. Lo llama el cliente (pulir-runpod.js).
#
# Pedido (input):
#   trabajo   id del trabajo (carpeta /runpod-volume/trabajos/<trabajo>/ en el disco de RunPod)
#   paquete   ruta en el disco del paquete .tar.gz con el código, la configuración y los archivos de la marca
#   script    "receta-ffmpeg" o "pulir-ffmpeg" (lo único que se deja correr)
#   args      argumentos, con rutas RELATIVAS a la carpeta del bot
#   entradas  rutas relativas que el servidor dejó en la carpeta del trabajo (se copian a la carpeta local)
#   salidas   rutas relativas que hay que devolver (se copian de vuelta a la carpeta del trabajo)
# Respuesta: {"codigo": N, "salida": "lo que escribió el script", "segundos": N} o {"error": "..."}.
#
# Nunca recibe llaves: lo pesado no llama a ninguna IA (el gancho y Whisper grande se hacen en el servidor).
import os
import re
import shutil
import subprocess
import tarfile
import time

import runpod

DISCO = os.environ.get("DISCO_RUNPOD", "/runpod-volume")
PERMITIDOS = {"receta-ffmpeg", "pulir-ffmpeg"}
SEGURA = re.compile(r"^(?!/)(?!.*\.\.)[\w./ ()-]+$")


def segura(rel):
    if not isinstance(rel, str) or not SEGURA.match(rel):
        raise ValueError(f"ruta no permitida: {rel!r}")
    return rel


def preparar(paquete, destino):
    # El paquete se desempaca una vez por versión en el disco local del trabajador (más rápido que el de red).
    marca = os.path.join(destino, ".listo")
    if os.path.exists(marca):
        return
    shutil.rmtree(destino, ignore_errors=True)
    os.makedirs(destino)
    with tarfile.open(os.path.join(DISCO, segura(paquete))) as t:
        t.extractall(destino, filter="data")
    open(marca, "w").close()


def manejar(evento):
    e = evento.get("input") or {}
    inicio = time.time()
    try:
        trabajo = segura(str(e["trabajo"]))
        script = str(e["script"])
        if script not in PERMITIDOS:
            raise ValueError(f"script no permitido: {script}")
        paquete = segura(str(e["paquete"]))
        args = [str(a) for a in e.get("args") or []]
        version = os.path.basename(paquete).split(".")[0]
        codigo = os.path.join("/tmp/cima", version)
        preparar(paquete, codigo)
        carpeta_disco = os.path.join(DISCO, "trabajos", trabajo)
        raiz = os.path.join("/tmp/trabajos", trabajo)
        shutil.rmtree(raiz, ignore_errors=True)
        os.makedirs(raiz)
        # El bot completo vive en la carpeta del trabajo: código y marca por enlace, entradas copiadas.
        for nombre in os.listdir(codigo):
            if nombre != ".listo":
                os.symlink(os.path.join(codigo, nombre), os.path.join(raiz, nombre))
        for rel in e.get("entradas") or []:
            destino = os.path.join(raiz, segura(rel))
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            shutil.copyfile(os.path.join(carpeta_disco, rel), destino)
        for rel in e.get("salidas") or []:
            os.makedirs(os.path.dirname(os.path.join(raiz, segura(rel))), exist_ok=True)
        hilos = str(os.cpu_count() or 4)
        entorno = {**os.environ, "WHISPER_PYTHON": "/opt/venv/bin/python", "WHISPER_HILOS": hilos,
                   "HF_HOME": os.path.join(DISCO, "hf"), "CIMA_EN_RUNPOD": "1", "WHISPER_RUNPOD": "0"}
        # --preserve-symlinks: que el bot crea que vive en la carpeta del trabajo (sus rutas salen de ahí).
        r = subprocess.run(["node", "--preserve-symlinks", "--preserve-symlinks-main", os.path.join(raiz, "src", f"{script}.js"), *args],
                           cwd=raiz, env=entorno, capture_output=True, text=True, timeout=int(e.get("tope_s", 1500)))
        salida = (r.stdout or "") + (r.stderr or "")
        devueltas = []
        for rel in e.get("salidas") or []:
            origen = os.path.join(raiz, rel)
            if os.path.exists(origen):
                destino = os.path.join(carpeta_disco, rel)
                os.makedirs(os.path.dirname(destino), exist_ok=True)
                shutil.copyfile(origen, destino)
                devueltas.append(rel)
        shutil.rmtree(raiz, ignore_errors=True)
        return {"codigo": r.returncode, "salida": salida[-20000:], "devueltas": devueltas, "segundos": round(time.time() - inicio, 1), "hilos": int(hilos)}
    except Exception as err:  # el servidor sigue con el pulido de siempre
        return {"error": f"{type(err).__name__}: {err}"[:500], "segundos": round(time.time() - inicio, 1)}


runpod.serverless.start({"handler": manejar})
