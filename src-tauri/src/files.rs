//! Abertura de arquivos via diálogo nativo.
//!
//! Modelo de segurança: a UI não pode pedir a leitura de um caminho qualquer. Ela pede ao Rust
//! que abra o diálogo; o Rust registra os arquivos escolhidos pelo usuário sob IDs de uso único
//! e só esses IDs podem ser lidos, uma única vez, com limite de tamanho.

use serde::Serialize;
use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::Mutex;
use tauri::{ipc::Response, AppHandle, State};
use tauri_plugin_dialog::DialogExt;

/// Tamanho máximo de imagem aceito para abertura (512 MiB).
pub const MAX_IMAGE_BYTES: u64 = 512 * 1024 * 1024;
pub const IMAGE_EXTENSIONS: &[&str] = &["png", "jpg", "jpeg", "webp", "tif", "tiff", "bmp", "gif"];

#[derive(Default)]
pub struct PickedFiles {
    inner: Mutex<PickedInner>,
}

#[derive(Default)]
struct PickedInner {
    next_id: u64,
    files: HashMap<u64, PathBuf>,
}

impl PickedFiles {
    fn register(&self, path: PathBuf) -> u64 {
        let mut g = self.inner.lock().expect("lock envenenado");
        g.next_id += 1;
        let id = g.next_id;
        g.files.insert(id, path);
        id
    }

    /// Retira o caminho do registro (uso único).
    fn take(&self, id: u64) -> Option<PathBuf> {
        self.inner.lock().expect("lock envenenado").files.remove(&id)
    }
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PickedFile {
    pub id: u64,
    pub name: String,
    pub size_bytes: u64,
}

/// Abre o diálogo nativo de seleção de imagens. Retorna lista vazia se o usuário cancelar.
#[tauri::command]
pub async fn pick_images(
    app: AppHandle,
    state: State<'_, PickedFiles>,
    multiple: bool,
) -> Result<Vec<PickedFile>, String> {
    let dialog = app
        .dialog()
        .file()
        .set_title(if multiple { "Abrir imagens" } else { "Abrir imagem" })
        .add_filter("Imagens", IMAGE_EXTENSIONS);

    // O diálogo bloqueia até o usuário responder; roda fora das threads do runtime assíncrono.
    let picked = tauri::async_runtime::spawn_blocking(move || {
        if multiple {
            dialog.blocking_pick_files()
        } else {
            dialog.blocking_pick_file().map(|f| vec![f])
        }
    })
    .await
    .map_err(|e| format!("falha no diálogo: {e}"))?
    .unwrap_or_default();

    let mut out = Vec::with_capacity(picked.len());
    for fp in picked {
        let path = fp.into_path().map_err(|e| format!("caminho inválido: {e}"))?;
        let meta = std::fs::metadata(&path).map_err(|e| format!("não foi possível ler o arquivo: {e}"))?;
        if !meta.is_file() {
            return Err("o item selecionado não é um arquivo".into());
        }
        let name = path
            .file_name()
            .map(|n| n.to_string_lossy().into_owned())
            .unwrap_or_else(|| "imagem".into());
        if meta.len() > MAX_IMAGE_BYTES {
            return Err(format!(
                "\"{name}\" excede o limite de {} MB",
                MAX_IMAGE_BYTES / 1024 / 1024
            ));
        }
        let id = state.register(path);
        out.push(PickedFile { id, name, size_bytes: meta.len() });
    }
    Ok(out)
}

/// Lê os bytes de um arquivo previamente escolhido no diálogo (uso único).
/// Retorno binário bruto (sem JSON), chega à UI como ArrayBuffer.
#[tauri::command]
pub async fn read_picked_file(state: State<'_, PickedFiles>, id: u64) -> Result<Response, String> {
    let path = state.take(id).ok_or("arquivo não autorizado ou já lido")?;
    let bytes = tauri::async_runtime::spawn_blocking(move || -> Result<Vec<u8>, String> {
        let len = std::fs::metadata(&path).map_err(|e| e.to_string())?.len();
        if len > MAX_IMAGE_BYTES {
            return Err("arquivo excede o limite de tamanho".into());
        }
        std::fs::read(&path).map_err(|e| e.to_string())
    })
    .await
    .map_err(|e| e.to_string())??;
    Ok(Response::new(bytes))
}

/// Diálogo nativo de seleção de pasta (ex.: local da biblioteca). Retorna `None` se cancelado.
/// O caminho escolhido pelo próprio usuário é enviado ao backend, que valida permissões e restrições.
#[tauri::command]
pub async fn pick_directory(app: AppHandle, title: String) -> Result<Option<String>, String> {
    let dialog = app.dialog().file().set_title(title);
    let picked = tauri::async_runtime::spawn_blocking(move || dialog.blocking_pick_folder())
        .await
        .map_err(|e| format!("falha no diálogo: {e}"))?;
    match picked {
        None => Ok(None),
        Some(fp) => fp.into_path().map(|p| Some(p.display().to_string())).map_err(|e| e.to_string()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ids_sao_de_uso_unico() {
        let reg = PickedFiles::default();
        let id = reg.register(PathBuf::from("a.png"));
        assert_eq!(reg.take(id), Some(PathBuf::from("a.png")));
        assert_eq!(reg.take(id), None);
    }

    #[test]
    fn ids_desconhecidos_sao_rejeitados() {
        let reg = PickedFiles::default();
        reg.register(PathBuf::from("a.png"));
        assert_eq!(reg.take(999), None);
    }
}
