"""ClipForge para Windows: icone na bandeja + motor sem janela preta + janela propria.

Uso:
    pythonw clipforge_desktop.py                abre (ou traz de volta) o ClipForge
    pythonw clipforge_desktop.py --sem-janela   inicia so a bandeja e o motor
    pythonw clipforge_desktop.py --sair         pede para o app aberto fechar (usado pelo instalador);
                                                devolve 2 se houver video em processamento

O programa fica em {app}; os dados do usuario (videos, modelos, .env) ficam em
%LOCALAPPDATA%\\ClipForge e sobrevivem a atualizacoes e a desinstalacao.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
import winreg
from ctypes import wintypes
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
_DEFAULT_HOME = Path(os.environ["LOCALAPPDATA"]) / "ClipForge"
HOME = Path(os.getenv("CLIPFORGE_HOME") or _DEFAULT_HOME).resolve()
DATA, MODELS, LOGS = HOME / "data", HOME / "models", HOME / "logs"
RUNTIME, SETTINGS, ENV_FILE = HOME / "runtime.json", HOME / "app.json", HOME / ".env"
PYTHON = APP / "python" / "python.exe"
PORTS = [8000, *range(8010, 8020)]   # 8000 primeiro: e o endereco cadastrado nos logins
CREATE_NO_WINDOW = 0x08000000
# instancias com outra pasta de dados (testes) nao se misturam com a instalada
_SUFFIX = "" if HOME == _DEFAULT_HOME.resolve() else "-" + hashlib.sha1(str(HOME).lower().encode()).hexdigest()[:8]
MUTEX_NAME, QUIT_EVENT = f"ClipForgeDesktop{_SUFFIX}", f"ClipForgeDesktopQuit{_SUFFIX}"

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
u32 = ctypes.WinDLL("user32", use_last_error=True)
for _f in ("CreateMutexW", "OpenMutexW", "CreateEventW", "OpenEventW", "CreateJobObjectW"):
    getattr(k32, _f).restype = wintypes.HANDLE
k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
k32.OpenMutexW.argtypes = k32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
k32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
k32.SetEvent.argtypes = k32.CloseHandle.argtypes = [wintypes.HANDLE]
u32.MessageBoxW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT]


def message(text: str, flags: int = 0x40) -> int:
    """MessageBox (0x40 info, 0x10 erro, 0x34 sim/nao com alerta). 6 = Sim."""
    return u32.MessageBoxW(None, text, "ClipForge", flags | 0x10000)   # 0x10000 = traz para frente


def log(text: str) -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    with (LOGS / "app.log").open("a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_settings(**kw) -> None:
    SETTINGS.write_text(json.dumps({**read_json(SETTINGS), **kw}), encoding="utf-8")


def active_jobs() -> int:
    """Videos na fila ou rodando (direto do banco: a API pode exigir login)."""
    db = DATA / "clipforge.db"
    if not db.is_file():
        return 0
    try:
        c = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True, timeout=5)
        try:
            return c.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0]
        finally:
            c.close()
    except sqlite3.OperationalError as e:
        if "no such table" in str(e):
            return 0
        raise


# ------------------------------------------------------------------ janela

def chromium_path() -> str | None:
    """Navegador padrao, se for Chromium; senao Edge ou Chrome.

    Usar o padrao importa: o link de login que chega por e-mail abre nele, e o login so termina
    no mesmo navegador em que comecou.
    """
    order = ["msedge.exe", "chrome.exe", "brave.exe"]
    try:
        key = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            prog = winreg.QueryValueEx(k, "ProgId")[0]
        for prefix, exe in (("ChromeHTML", "chrome.exe"), ("MSEdge", "msedge.exe"), ("Brave", "brave.exe")):
            if prog.startswith(prefix):
                order.insert(0, exe)
    except OSError:
        pass
    for exe in order:
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                    path = winreg.QueryValueEx(k, None)[0].strip('"')
                if Path(path).is_file():
                    return path
            except OSError:
                continue
    return None


# A porta de entrada e sempre o site; o motor deste PC entra como turbo (?pc=1).
# Sem internet, abre a interface servida pelo proprio motor.
SITE = os.getenv("CLIPFORGE_SITE", "https://clip-forge-rose.vercel.app").rstrip("/")


def _site_online() -> bool:
    try:
        with urllib.request.urlopen(SITE + "/manifest.webmanifest", timeout=4) as r:
            return r.status == 200
    except Exception:
        return False


def open_window(port: int) -> None:
    local = f"http://127.0.0.1:{port}"
    url = f"{SITE}/?pc=1&engine={local}#home" if _site_online() else local + "/"
    exe = chromium_path()
    if exe:
        subprocess.Popen([exe, f"--app={url}", "--window-size=1320,880"], close_fds=True)
    else:
        webbrowser.open(url)


# ------------------------------------------------------------------ motor

class _Limits(ctypes.Structure):
    class _Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]
    _fields_ = [("Basic", _Basic), ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t)]


def kill_on_close_job() -> int:
    """Grupo de processos: se a bandeja fechar ou travar, motor e FFmpeg fecham junto."""
    job = k32.CreateJobObjectW(None, None)
    lim = _Limits()
    lim.Basic.LimitFlags = 0x2000   # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not job or not k32.SetInformationJobObject(job, 9, ctypes.byref(lim), ctypes.sizeof(lim)):
        raise ctypes.WinError(ctypes.get_last_error())
    return job


def free_port() -> int:
    for port in PORTS:
        with socket.socket() as s:
            # exclusivo em 0.0.0.0: falha se QUALQUER endereco deste PC ja usa a porta
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                s.bind(("0.0.0.0", port))
                return port
            except OSError:
                continue
    raise RuntimeError("As portas 8000 e 8010 a 8019 estao todas ocupadas neste PC.")


def engine_env(port: int, lan: bool) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k.upper() not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV")}
    env.update(
        CLIPFORGE_DATA_DIR=str(DATA), CLIPFORGE_MODELS_DIR=str(MODELS), CLIPFORGE_ENV_FILE=str(ENV_FILE),
        CLIPFORGE_FFMPEG=str(APP / "bin" / "ffmpeg.exe"), CLIPFORGE_FFPROBE=str(APP / "bin" / "ffprobe.exe"),
        CLIPFORGE_NODE=str(APP / "bin" / "node.exe"), CLIPFORGE_MOTION_CACHE=str(HOME / "cache" / "motion"),
        CLIPFORGE_HOST="0.0.0.0" if lan else "127.0.0.1", CLIPFORGE_PORT=str(port),
        PATH=f"{APP / 'bin'};{env.get('PATH', '')}", PYTHONNOUSERSITE="1", PYTHONIOENCODING="utf-8",
        PYTHONUNBUFFERED="1", HF_HUB_DISABLE_SYMLINKS_WARNING="1",
    )
    return env


class Engine:
    def __init__(self) -> None:
        self.proc: subprocess.Popen | None = None
        self.job = 0
        self.port = 0
        self.lan = bool(read_json(SETTINGS).get("lan"))
        self.lock = threading.RLock()

    def spawn(self, args: list, cwd: Path, logname: str) -> subprocess.Popen:
        path = LOGS / logname
        if path.is_file() and path.stat().st_size > 2_000_000:
            path.replace(path.with_suffix(".old.log"))
        with path.open("a", encoding="utf-8") as out:
            p = subprocess.Popen([str(a) for a in args], cwd=cwd, env=engine_env(self.port, self.lan),
                                 stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                 creationflags=CREATE_NO_WINDOW)
        if not k32.AssignProcessToJobObject(self.job, int(p._handle)):   # type: ignore[attr-defined]
            log(f"aviso: processo {p.pid} fora do grupo ({ctypes.get_last_error()})")
        return p

    def healthy(self) -> bool:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/health", timeout=5) as r:
                return Path(json.load(r)["data_dir"]) == DATA
        except (OSError, ValueError, KeyError):
            return False

    def start(self, timeout: float = 90) -> None:
        with self.lock:
            self.port = self.port or free_port()
            self.job = kill_on_close_job()
            self.proc = self.spawn([PYTHON, "-m", "app.main"], APP / "backend", "motor.log")
            end = time.time() + timeout
            while not self.healthy():
                if self.proc.poll() is not None or time.time() > end:
                    self.stop()
                    raise RuntimeError("O motor do ClipForge nao abriu.")
                time.sleep(0.25)
            RUNTIME.write_text(json.dumps({"port": self.port, "lan": self.lan}), encoding="utf-8")
            log(f"motor pronto na porta {self.port} (celular: {self.lan})")

    def stop(self) -> None:
        with self.lock:
            proc, job, self.proc, self.job = self.proc, self.job, None, 0
            if job:
                k32.TerminateJobObject(job, 0)
                k32.CloseHandle(job)
            if proc:
                proc.wait(15)
            RUNTIME.unlink(missing_ok=True)

    def restart(self, lan: bool) -> None:
        with self.lock:
            self.stop()
            self.lan = lan
            self.start()
            save_settings(lan=lan)

    def phone_link(self) -> tuple[str, str]:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))   # nao envia nada: so descobre o IP da rede
            ip = s.getsockname()[0]
        key = (DATA / "codigo_celular.txt").read_text(encoding="utf-8").strip()
        return f"http://{ip}:{self.port}/?key={key}", key


# ------------------------------------------------------------------ bandeja

class Tray:
    def __init__(self, engine: Engine) -> None:
        import pystray
        from PIL import Image

        self.engine = engine
        self.closing = False
        item, sep = pystray.MenuItem, pystray.Menu.SEPARATOR
        self.icon = pystray.Icon("ClipForge", Image.open(APP / "desktop" / "clipforge.ico"), "ClipForge", pystray.Menu(
            item("Abrir ClipForge", lambda: open_window(engine.port), default=True),
            sep,
            item("Modo celular (Wi-Fi)", lambda: self.run(self.toggle_lan), checked=lambda _i: engine.lan),
            item("Link para o celular", lambda: self.run(self.show_link), visible=lambda _i: engine.lan),
            sep,
            item("Pasta dos dados e videos", lambda: os.startfile(DATA)),
            item("Registros (logs)", lambda: os.startfile(LOGS)),
            sep,
            item("Sair", lambda: self.run(self.ask_quit)),
        ))

    def run(self, fn) -> None:
        """Acoes demoradas fora da thread do menu, com o erro visivel."""
        def go() -> None:
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                log(traceback.format_exc())
                message(f"{e}\n\nDetalhes em: {LOGS}", 0x10)
        threading.Thread(target=go, daemon=True).start()

    def confirm_jobs(self, action: str) -> bool:
        n = active_jobs()
        return not n or message(f"Ha {n} video(s) em processamento. {action} agora cancela esse trabalho.\n\nContinuar?",
                                0x34) == 6

    def toggle_lan(self) -> None:
        lan = not self.engine.lan
        if not self.confirm_jobs("Mudar o modo celular"):
            return
        if lan:
            message("O ClipForge vai aceitar o celular na mesma rede Wi-Fi, com codigo de acesso.\n\n"
                    "Se o Windows perguntar sobre o firewall, marque so \"Redes privadas\" e clique em Permitir acesso.")
        self.engine.restart(lan)
        self.icon.update_menu()
        if lan:
            self.show_link()

    def show_link(self) -> None:
        url, key = self.engine.phone_link()
        message(f"No celular, no mesmo Wi-Fi deste PC, abra:\n\n{url}\n\nCodigo de acesso: {key}\n\n"
                "Voce tambem pode ler o QR code no Painel do ClipForge.")

    def ask_quit(self) -> None:
        if self.confirm_jobs("Sair"):
            self.quit()

    def quit(self) -> None:
        self.closing = True
        self.engine.stop()
        self.icon.stop()

    def watch(self, quit_event: int) -> None:
        """Espera o pedido do instalador para fechar e reabre o motor se ele cair (3x em 10 min)."""
        falls: list[float] = []
        while not self.closing:
            if k32.WaitForSingleObject(quit_event, 1000) == 0:
                log("fechando a pedido do instalador")
                self.quit()
                return
            with self.engine.lock:
                proc = self.engine.proc
                if self.closing or proc is None or proc.poll() is None:
                    continue
                falls = [t for t in falls if time.time() - t < 600] + [time.time()]
                log(f"motor caiu (codigo {proc.returncode})")
                self.engine.stop()
                if len(falls) <= 3:
                    try:
                        self.engine.start()
                        continue
                    except RuntimeError:
                        log(traceback.format_exc())
            message(f"O motor do ClipForge parou e nao voltou.\n\nDetalhes em: {LOGS}", 0x10)
            self.quit()

    def first_run(self) -> None:
        """Baixa em segundo plano o que nao vem no instalador (modelo de fala e Chrome dos templates animados)."""
        if read_json(SETTINGS).get("prepared"):
            return
        self.icon.notify("Baixando os modelos de IA (cerca de 600 MB, so na 1a vez). Voce ja pode usar o app.", "ClipForge")
        code = "from faster_whisper import download_model; from app import config; " \
               "download_model(config.WHISPER_MODEL, cache_dir=str(config.MODELS_DIR / 'whisper'))"
        steps = [([PYTHON, "-c", code], APP / "backend"),
                 ([APP / "bin" / "node.exe", "scripts/render-motion.mjs", "--prepare"], APP / "frontend")]
        ok = True
        for args, cwd in steps:
            with self.engine.lock:
                if self.closing:
                    return
                p = self.engine.spawn(args, cwd, "preparo.log")
            ok = p.wait() == 0 and ok
        if self.closing:
            return
        if ok:
            save_settings(prepared=True)
        self.icon.notify("Tudo pronto para editar." if ok else
                         "Parte dos modelos nao baixou. O app tenta de novo na proxima abertura.", "ClipForge")


# ------------------------------------------------------------------ entrada

def request_quit() -> int:
    mutex = k32.OpenMutexW(0x00100000, False, MUTEX_NAME)
    if not mutex:
        return 0
    k32.CloseHandle(mutex)
    if active_jobs():
        return 2
    event = k32.OpenEventW(0x0002, False, QUIT_EVENT)
    if event:
        k32.SetEvent(event)
        k32.CloseHandle(event)
    end = time.time() + 30
    while time.time() < end:
        mutex = k32.OpenMutexW(0x00100000, False, MUTEX_NAME)
        if not mutex:
            return 0
        k32.CloseHandle(mutex)
        time.sleep(0.2)
    return 1


def main(argv: list[str]) -> int:
    if "--sair" in argv:
        return request_quit()
    k32.CreateMutexW(None, False, MUTEX_NAME)
    if ctypes.get_last_error() == 183:   # ja aberto: so mostra a janela
        end = time.time() + 90
        while time.time() < end:
            port = read_json(RUNTIME).get("port")
            if port:
                open_window(port)
                return 0
            time.sleep(0.3)
        return 1
    for d in (HOME, DATA, MODELS, LOGS):
        d.mkdir(parents=True, exist_ok=True)
    RUNTIME.unlink(missing_ok=True)
    if not ENV_FILE.exists():
        shutil.copyfile(APP / ".env.example", ENV_FILE)
    quit_event = k32.CreateEventW(None, True, False, QUIT_EVENT)
    engine = Engine()
    engine.start()
    tray = Tray(engine)

    def ready(icon) -> None:
        icon.visible = True
        if "--sem-janela" not in argv:
            open_window(engine.port)
        threading.Thread(target=tray.watch, args=(quit_event,), daemon=True).start()
        tray.run(tray.first_run)

    tray.icon.run(setup=ready)
    engine.stop()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as exc:  # noqa: BLE001
        log(traceback.format_exc())
        message(f"Nao consegui abrir o ClipForge.\n\n{exc}\n\nDetalhes em: {LOGS}", 0x10)
        sys.exit(1)
