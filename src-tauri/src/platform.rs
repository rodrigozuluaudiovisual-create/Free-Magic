//! Detecção de plataforma e diretórios padrão do usuário.

use serde::Serialize;
use std::path::PathBuf;
use tauri::{AppHandle, Manager, Runtime};

/// Nome da pasta do aplicativo dentro dos diretórios de dados do sistema.
pub const APP_DIR_NAME: &str = "FreeMagic";
/// Nome da pasta padrão da biblioteca dentro de "Imagens" do usuário.
pub const LIBRARY_DIR_NAME: &str = "FREE MAGIC";

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PlatformInfo {
    /// "windows", "macos", "linux"
    pub os: &'static str,
    /// "x86_64", "aarch64"
    pub arch: &'static str,
    pub app_version: String,
    /// Dados internos (banco, configuração, runtime Python). Nunca a pasta de instalação.
    pub app_data_dir: Option<String>,
    /// Sugestão de local para a biblioteca; o usuário poderá escolher outro (Fase 3).
    pub default_library_dir: Option<String>,
}

/// Diretório de dados do app:
/// Windows `%LOCALAPPDATA%\FreeMagic`, macOS `~/Library/Application Support/FreeMagic`,
/// Linux `~/.local/share/FreeMagic`.
pub fn app_data_dir<R: Runtime>(app: &AppHandle<R>) -> Option<PathBuf> {
    let paths = app.path();
    let base = if cfg!(target_os = "macos") { paths.data_dir() } else { paths.local_data_dir() };
    base.ok().map(|p| p.join(APP_DIR_NAME))
}

pub fn default_library_dir<R: Runtime>(app: &AppHandle<R>) -> Option<PathBuf> {
    app.path().picture_dir().ok().map(|p| p.join(LIBRARY_DIR_NAME))
}

#[tauri::command]
pub fn get_platform_info(app: AppHandle) -> PlatformInfo {
    PlatformInfo {
        os: std::env::consts::OS,
        arch: std::env::consts::ARCH,
        app_version: app.package_info().version.to_string(),
        app_data_dir: app_data_dir(&app).map(|p| p.display().to_string()),
        default_library_dir: default_library_dir(&app).map(|p| p.display().to_string()),
    }
}
