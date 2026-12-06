//! Ciclo de vida do backend Python local.
//!
//! - Porta livre aleatória em 127.0.0.1 e token de sessão de 256 bits, gerados a cada execução.
//! - O backend recebe porta/token por variáveis de ambiente (nunca por linha de comando, que é visível
//!   a outros processos) e só aceita conexões do loopback com esse token.
//! - O backend recebe o PID do app e o vigia: se o app travar ou for encerrado à força, o backend
//!   se desliga sozinho, sem deixar processos órfãos. No fechamento normal, o app pede o desligamento
//!   gracioso por `POST /system/shutdown` (autenticado).
//!
//! Dois modos:
//! - **desenvolvimento**: código em `<repo>/backend`, ambiente em `backend/.venv`, `uv` do sistema;
//!   sincronizado automaticamente a cada início.
//! - **instalado**: código e `uv.exe` embutidos como recursos do instalador; Python e pacotes em
//!   `<dados do app>/runtime/`. Na primeira execução (ou após uma atualização que mude o `uv.lock`) o
//!   app fica em `setup_required` e só baixa algo quando o usuário confirma no assistente.
//!
//! A variante do PyTorch escolhida no AI Engine Manager fica em `<dados>/runtime.json` e é sempre
//! passada ao `uv sync` (`--extra`), para que a sincronização não remova o runtime instalado.

use serde::Serialize;
use std::fs::OpenOptions;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};
use tauri::{AppHandle, Emitter, Manager, Runtime, State};

use crate::platform::{app_data_dir, default_library_dir};

pub const STATUS_EVENT: &str = "backend://status";
const STARTUP_TIMEOUT: Duration = Duration::from_secs(120);

#[derive(Debug, Clone, Serialize, PartialEq)]
#[serde(rename_all = "snake_case")]
pub enum BackendStatus {
    Starting,
    Ready,
    Failed,
    Unavailable,
    Stopped,
    SetupRequired,
    Provisioning,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct BackendConnection {
    pub status: BackendStatus,
    pub url: Option<String>,
    pub token: Option<String>,
    pub message: Option<String>,
    pub log_file: Option<String>,
}

impl BackendConnection {
    fn with(status: BackendStatus, message: impl Into<String>) -> Self {
        Self { status, url: None, token: None, message: Some(message.into()), log_file: None }
    }
}

pub struct BackendState {
    conn: Mutex<BackendConnection>,
    child: Mutex<Option<Child>>,
}

impl Default for BackendState {
    fn default() -> Self {
        Self {
            conn: Mutex::new(BackendConnection::with(BackendStatus::Starting, "Iniciando o backend local…")),
            child: Mutex::new(None),
        }
    }
}

#[tauri::command]
pub fn get_backend_connection(state: State<'_, BackendState>) -> BackendConnection {
    state.conn.lock().expect("lock").clone()
}

fn publish<R: Runtime>(app: &AppHandle<R>, conn: BackendConnection) {
    *app.state::<BackendState>().conn.lock().expect("lock") = conn.clone();
    let _ = app.emit(STATUS_EVENT, conn);
}

/// Inicia o backend em uma thread própria (não atrasa a abertura da janela).
pub fn start<R: Runtime>(app: AppHandle<R>) {
    std::thread::Builder::new()
        .name("backend-launcher".into())
        .spawn(move || {
            let conn = match launch(&app) {
                Ok(conn) => conn,
                Err(conn) => conn,
            };
            publish(&app, conn);
        })
        .expect("falha ao criar thread do backend");
}

/// Encerra o backend: pede desligamento gracioso e, se necessário, força.
pub fn stop<R: Runtime>(app: &AppHandle<R>) {
    let state = app.state::<BackendState>();
    let conn = state.conn.lock().expect("lock").clone();
    let child = state.child.lock().expect("lock").take();
    if let Some(mut child) = child {
        if let (Some(url), Some(token)) = (&conn.url, &conn.token) {
            if let Some(port) = url.rsplit(':').next().and_then(|p| p.parse::<u16>().ok()) {
                request_shutdown(port, token);
            }
        }
        let deadline = Instant::now() + Duration::from_secs(8);
        while Instant::now() < deadline {
            if let Ok(Some(_)) = child.try_wait() {
                break;
            }
            std::thread::sleep(Duration::from_millis(100));
        }
        if let Ok(None) = child.try_wait() {
            let _ = child.kill();
            let _ = child.wait();
        }
    }
    *state.conn.lock().expect("lock") = BackendConnection::with(BackendStatus::Stopped, "Backend encerrado");
}

fn launch<R: Runtime>(app: &AppHandle<R>) -> Result<BackendConnection, BackendConnection> {
    let unavailable = |m: String| BackendConnection::with(BackendStatus::Unavailable, m);
    let failed = |m: String| BackendConnection::with(BackendStatus::Failed, m);

    let layout = Layout::detect(app).ok_or_else(|| {
        unavailable("O código do backend não foi encontrado nesta instalação. Reinstale o FREE MAGIC.".into())
    })?;
    let data_dir = layout.data_dir.clone();
    let library_dir =
        default_library_dir(app).ok_or_else(|| failed("não foi possível determinar a pasta de imagens do usuário".into()))?;
    let logs_dir = data_dir.join("logs");
    std::fs::create_dir_all(&logs_dir).map_err(|e| failed(format!("não foi possível criar {}: {e}", logs_dir.display())))?;
    let log_path = logs_dir.join("backend.log");
    let backend_dir = layout.backend_dir.clone();
    let python = layout.python();

    if layout.bundled {
        // Instalado: só prossegue se o ambiente já foi preparado (com consentimento) para este uv.lock
        if !layout.provisioned() {
            return Err(BackendConnection::with(BackendStatus::SetupRequired, layout.setup_message()));
        }
    } else if let Some(uv) = &layout.uv {
        // Desenvolvimento: sincroniza dependências (rápido quando nada mudou)
        publish(app, BackendConnection::with(BackendStatus::Starting, "Preparando o ambiente Python…"));
        let out = layout
            .sync_command(uv)
            .output()
            .map_err(|e| failed(format!("falha ao executar uv: {e}")))?;
        if !out.status.success() {
            let err = String::from_utf8_lossy(&out.stderr);
            return Err(failed(format!("uv sync falhou: {}", last_lines(&err, 6))));
        }
    }
    if !python.is_file() {
        return Err(unavailable(
            "Python do backend não encontrado. Instale o uv (winget install astral-sh.uv) e reinicie o app.".into(),
        ));
    }

    let port = free_port().map_err(|e| failed(format!("nenhuma porta local disponível: {e}")))?;
    let token = new_token().map_err(|e| failed(format!("falha ao gerar token: {e}")))?;
    let log = OpenOptions::new()
        .create(true)
        .append(true)
        .open(&log_path)
        .map_err(|e| failed(format!("não foi possível abrir o log: {e}")))?;
    let log_err = log.try_clone().map_err(|e| failed(e.to_string()))?;

    let mut forbidden = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            forbidden.push(dir.to_path_buf());
        }
    }
    let forbidden = std::env::join_paths(forbidden).unwrap_or_default();

    let mut cmd = hidden(Command::new(&python));
    layout.apply_env(&mut cmd);
    let child = cmd
        .args(["-m", "free_magic_backend"])
        .current_dir(&backend_dir)
        .env("FREE_MAGIC_PORT", port.to_string())
        .env("FREE_MAGIC_TOKEN", &token)
        .env("FREE_MAGIC_DATA_DIR", &data_dir)
        .env("FREE_MAGIC_LIBRARY_DIR", &library_dir)
        .env("FREE_MAGIC_FORBIDDEN_DIRS", forbidden)
        .env("FREE_MAGIC_PARENT_PID", std::process::id().to_string())
        .env("PYTHONUNBUFFERED", "1")
        .env("PYTHONIOENCODING", "utf-8")
        .stdin(Stdio::null())
        .stdout(Stdio::from(log))
        .stderr(Stdio::from(log_err))
        .spawn()
        .map_err(|e| failed(format!("falha ao iniciar o backend: {e}")))?;
    *app.state::<BackendState>().child.lock().expect("lock") = Some(child);

    let deadline = Instant::now() + STARTUP_TIMEOUT;
    loop {
        if health_ok(port) {
            break;
        }
        let exited = {
            let state = app.state::<BackendState>();
            let mut guard = state.child.lock().expect("lock");
            match guard.as_mut().map(|c| c.try_wait()) {
                Some(Ok(Some(status))) => Some(status.to_string()),
                None => Some("encerrado".into()),
                _ => None,
            }
        };
        if let Some(status) = exited {
            let tail = std::fs::read_to_string(&log_path).map(|s| last_lines(&s, 8)).unwrap_or_default();
            let mut c = failed(format!("o backend encerrou ao iniciar ({status}). {tail}"));
            c.log_file = Some(log_path.display().to_string());
            return Err(c);
        }
        if Instant::now() > deadline {
            stop(app);
            return Err(failed("o backend não respondeu a tempo".into()));
        }
        std::thread::sleep(Duration::from_millis(200));
    }

    Ok(BackendConnection {
        status: BackendStatus::Ready,
        url: Some(format!("http://127.0.0.1:{port}")),
        token: Some(token),
        message: None,
        log_file: Some(log_path.display().to_string()),
    })
}

/// Onde estão o código, o ambiente Python e o `uv`, conforme o modo (desenvolvimento ou instalado).
struct Layout {
    backend_dir: PathBuf,
    data_dir: PathBuf,
    runtime_dir: PathBuf,
    bundled: bool,
    uv: Option<PathBuf>,
}

impl Layout {
    fn detect<R: Runtime>(app: &AppHandle<R>) -> Option<Self> {
        let backend_dir = locate_backend_dir(app)?;
        let data_dir = app_data_dir(app)?;
        let bundled = !cfg!(debug_assertions) && std::env::var_os("FREE_MAGIC_BACKEND_DIR").is_none();
        let uv = if bundled {
            app.path().resource_dir().ok().map(|d| strip_verbatim(d.join("uv").join("uv.exe"))).filter(|p| p.is_file())
        } else {
            locate_uv()
        };
        Some(Self { runtime_dir: data_dir.join("runtime"), backend_dir, data_dir, bundled, uv })
    }

    fn venv(&self) -> PathBuf {
        if self.bundled {
            self.runtime_dir.join("venv")
        } else {
            self.backend_dir.join(".venv")
        }
    }

    fn python(&self) -> PathBuf {
        if cfg!(windows) {
            self.venv().join("Scripts").join("python.exe")
        } else {
            self.venv().join("bin").join("python")
        }
    }

    fn stamp(&self) -> PathBuf {
        self.runtime_dir.join("provisioned.lock")
    }

    /// O ambiente foi preparado para exatamente este `uv.lock`?
    fn provisioned(&self) -> bool {
        let lock = std::fs::read(self.backend_dir.join("uv.lock")).ok();
        let stamp = std::fs::read(self.stamp()).ok();
        self.python().is_file() && lock.is_some() && lock == stamp
    }

    fn setup_message(&self) -> String {
        if self.python().is_file() {
            "Esta versão do FREE MAGIC precisa atualizar o ambiente Python local.".into()
        } else {
            "O FREE MAGIC precisa preparar o ambiente Python local (primeira execução).".into()
        }
    }

    /// Variante do PyTorch instalada pelo AI Engine Manager (`<dados>/runtime.json`).
    fn torch_variant(&self) -> Option<String> {
        let text = std::fs::read_to_string(self.data_dir.join("runtime.json")).ok()?;
        ["cu132", "cu126", "cpu"]
            .into_iter()
            .find(|v| text.contains(&format!("\"torch_variant\": \"{v}\"")) || text.contains(&format!("\"torch_variant\":\"{v}\"")))
            .map(String::from)
    }

    fn apply_env(&self, cmd: &mut Command) {
        cmd.env("FREE_MAGIC_RUNTIME_MODE", if self.bundled { "bundled" } else { "dev" });
        if let Some(uv) = &self.uv {
            cmd.env("FREE_MAGIC_UV", uv);
        }
        if self.bundled {
            cmd.env("UV_PROJECT_ENVIRONMENT", self.venv())
                .env("UV_PYTHON_INSTALL_DIR", self.runtime_dir.join("python"))
                .env("UV_CACHE_DIR", self.runtime_dir.join("cache"))
                .env("UV_PYTHON_PREFERENCE", "only-managed")
                .env("PYTHONPYCACHEPREFIX", self.runtime_dir.join("pycache"));
        }
    }

    fn sync_command(&self, uv: &Path) -> Command {
        let mut cmd = hidden(Command::new(uv));
        cmd.arg("sync").arg("--project").arg(&self.backend_dir).current_dir(&self.backend_dir);
        if self.bundled {
            cmd.args(["--frozen", "--no-dev"]);
        }
        if let Some(v) = self.torch_variant() {
            cmd.args(["--extra", &v]);
        }
        cmd.env("NO_COLOR", "1");
        self.apply_env(&mut cmd);
        cmd
    }
}

/// Assistente de primeira execução: prepara o ambiente Python (com o consentimento dado na interface)
/// e então inicia o backend. O progresso (linhas do uv) é publicado no evento de status.
#[tauri::command]
pub fn provision_backend<R: Runtime>(app: AppHandle<R>, state: State<'_, BackendState>) -> Result<(), String> {
    {
        let conn = state.conn.lock().expect("lock");
        if conn.status != BackendStatus::SetupRequired && conn.status != BackendStatus::Failed {
            return Err("o ambiente não precisa ser preparado agora".into());
        }
    }
    let layout = Layout::detect(&app).ok_or("código do backend não encontrado")?;
    if !layout.bundled {
        return Err("disponível apenas na versão instalada".into());
    }
    let uv = layout.uv.clone().ok_or("uv.exe não encontrado na instalação")?;
    publish(&app, BackendConnection::with(BackendStatus::Provisioning, "Iniciando…"));
    std::thread::spawn(move || {
        let result = (|| -> Result<(), String> {
            std::fs::create_dir_all(&layout.runtime_dir).map_err(|e| e.to_string())?;
            let mut child = layout
                .sync_command(&uv)
                .stdout(Stdio::piped())
                .stderr(Stdio::piped())
                .spawn()
                .map_err(|e| format!("falha ao executar uv: {e}"))?;
            let stderr = child.stderr.take().expect("stderr");
            let mut tail: Vec<String> = Vec::new();
            for line in std::io::BufRead::lines(std::io::BufReader::new(stderr)).map_while(Result::ok) {
                let line = line.trim().to_string();
                if line.is_empty() {
                    continue;
                }
                publish(&app, BackendConnection::with(BackendStatus::Provisioning, line.clone()));
                tail.push(line);
            }
            let status = child.wait().map_err(|e| e.to_string())?;
            if !status.success() {
                return Err(format!("uv sync falhou: {}", tail[tail.len().saturating_sub(4)..].join(" | ")));
            }
            std::fs::copy(layout.backend_dir.join("uv.lock"), layout.stamp()).map_err(|e| e.to_string())?;
            Ok(())
        })();
        match result {
            Ok(()) => {
                let conn = match launch(&app) {
                    Ok(c) | Err(c) => c,
                };
                publish(&app, conn);
            }
            Err(e) => publish(&app, BackendConnection::with(BackendStatus::Failed, e)),
        }
    });
    Ok(())
}

/// Pasta do código do backend. Desenvolvimento: `<repo>/backend`. Override: `FREE_MAGIC_BACKEND_DIR`.
fn locate_backend_dir<R: Runtime>(app: &AppHandle<R>) -> Option<PathBuf> {
    let candidates = [
        std::env::var_os("FREE_MAGIC_BACKEND_DIR").map(PathBuf::from),
        if cfg!(debug_assertions) {
            Some(Path::new(env!("CARGO_MANIFEST_DIR")).join("..").join("backend"))
        } else {
            None
        },
        app.path().resource_dir().ok().map(|d| d.join("backend")),
    ];
    candidates
        .into_iter()
        .flatten()
        .find(|d| d.join("free_magic_backend").join("__main__.py").is_file())
        .and_then(|d| d.canonicalize().ok())
        .map(strip_verbatim)
}

/// Remove o prefixo `\\?\` que `canonicalize` adiciona no Windows (alguns programas não o aceitam).
fn strip_verbatim(p: PathBuf) -> PathBuf {
    let s = p.to_string_lossy();
    match s.strip_prefix(r"\\?\") {
        Some(rest) if !rest.starts_with("UNC") => PathBuf::from(rest),
        _ => p,
    }
}

/// Procura o `uv`: variável `FREE_MAGIC_UV`, PATH e locais padrão dos instaladores (winget, brew, script oficial).
fn locate_uv() -> Option<PathBuf> {
    let exe = if cfg!(windows) { "uv.exe" } else { "uv" };
    if let Some(p) = std::env::var_os("FREE_MAGIC_UV").map(PathBuf::from).filter(|p| p.is_file()) {
        return Some(p);
    }
    if let Some(path) = std::env::var_os("PATH") {
        if let Some(p) = std::env::split_paths(&path).map(|d| d.join(exe)).find(|p| p.is_file()) {
            return Some(p);
        }
    }
    let home = std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }).map(PathBuf::from)?;
    let mut extra = vec![home.join(".local").join("bin").join(exe), home.join(".cargo").join("bin").join(exe)];
    if cfg!(windows) {
        if let Some(local) = std::env::var_os("LOCALAPPDATA").map(PathBuf::from) {
            extra.push(local.join("Microsoft").join("WinGet").join("Links").join(exe));
            // winget também instala em Packages\astral-sh.uv_*\uv.exe
            if let Ok(entries) = std::fs::read_dir(local.join("Microsoft").join("WinGet").join("Packages")) {
                for e in entries.flatten() {
                    if e.file_name().to_string_lossy().starts_with("astral-sh.uv_") {
                        extra.push(e.path().join(exe));
                    }
                }
            }
        }
    } else {
        extra.push(PathBuf::from("/opt/homebrew/bin/uv"));
        extra.push(PathBuf::from("/usr/local/bin/uv"));
    }
    extra.into_iter().find(|p| p.is_file())
}

/// No Windows, impede que processos filhos abram janelas de console.
fn hidden(mut cmd: Command) -> Command {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }
    cmd.stdin(Stdio::null());
    cmd
}

fn free_port() -> std::io::Result<u16> {
    Ok(TcpListener::bind("127.0.0.1:0")?.local_addr()?.port())
}

pub fn new_token() -> Result<String, getrandom::Error> {
    let mut buf = [0u8; 32];
    getrandom::fill(&mut buf)?;
    Ok(buf.iter().map(|b| format!("{b:02x}")).collect())
}

fn health_ok(port: u16) -> bool {
    let Ok(mut s) = TcpStream::connect_timeout(&([127, 0, 0, 1], port).into(), Duration::from_millis(300)) else {
        return false;
    };
    let _ = s.set_read_timeout(Some(Duration::from_millis(800)));
    if s.write_all(b"GET /health HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n").is_err() {
        return false;
    }
    let mut resp = String::new();
    let _ = s.read_to_string(&mut resp);
    resp.starts_with("HTTP/1.1 200") && resp.contains("\"free-magic\"")
}

fn request_shutdown(port: u16, token: &str) {
    let Ok(mut s) = TcpStream::connect_timeout(&([127, 0, 0, 1], port).into(), Duration::from_millis(500)) else {
        return;
    };
    let _ = s.set_read_timeout(Some(Duration::from_secs(2)));
    let req = format!(
        "POST /system/shutdown HTTP/1.0\r\nHost: 127.0.0.1\r\nAuthorization: Bearer {token}\r\nContent-Length: 0\r\n\r\n"
    );

    if s.write_all(req.as_bytes()).is_ok() {
        let mut buf = [0u8; 64];
        let _ = s.read(&mut buf);
    }
}

fn last_lines(s: &str, n: usize) -> String {
    let lines: Vec<&str> = s.lines().filter(|l| !l.trim().is_empty()).collect();
    lines[lines.len().saturating_sub(n)..].join(" | ")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn token_tem_64_hex_e_e_aleatorio() {
        let a = new_token().unwrap();
        let b = new_token().unwrap();
        assert_eq!(a.len(), 64);
        assert!(a.chars().all(|c| c.is_ascii_hexdigit()));
        assert_ne!(a, b);
    }

    #[test]
    fn porta_livre_no_loopback() {
        let p = free_port().unwrap();
        assert!(p > 0);
        assert!(TcpListener::bind(("127.0.0.1", p)).is_ok());
    }

    #[test]
    fn ultimas_linhas() {
        assert_eq!(last_lines("a\n\nb\nc\n", 2), "b | c");
    }

    #[test]
    fn remove_prefixo_verbatim() {
        assert_eq!(strip_verbatim(PathBuf::from(r"\\?\C:\x")), PathBuf::from(r"C:\x"));
    }
}
