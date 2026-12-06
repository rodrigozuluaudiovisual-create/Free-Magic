//! FREE MAGIC — shell desktop (Tauri 2).
//!
//! Responsabilidades nesta fase (Fase 2):
//! - janela nativa e ciclo de vida do app;
//! - informações de plataforma confiáveis (vindas do Rust, não do user agent);
//! - diálogos nativos de arquivo, com leitura feita pelo Rust (a UI nunca recebe caminhos arbitrários).
//!
//! - (Fase 3) iniciar e encerrar o backend Python local, entregando porta e token à interface.

// Sem janela de console no Windows em builds de release.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod backend;
mod files;
mod platform;

use tauri::Manager;

fn main() {
    let app = tauri::Builder::default()
        // Uma única instância: abrir o app de novo apenas traz a janela existente para a frente
        // (duas instâncias disputariam o mesmo banco e a mesma GPU).
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(w) = app.get_webview_window("main") {
                let _ = w.unminimize();
                let _ = w.show();
                let _ = w.set_focus();
            }
        }))
        .plugin(tauri_plugin_dialog::init())
        .manage(files::PickedFiles::default())
        .manage(backend::BackendState::default())
        .setup(|app| {
            backend::start(app.handle().clone());
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            platform::get_platform_info,
            files::pick_images,
            files::read_picked_file,
            files::pick_directory,
            backend::get_backend_connection,
            backend::provision_backend,
            backend::provision_backend,
        ])
        .build(tauri::generate_context!())
        .expect("falha ao iniciar o FREE MAGIC");

    app.run(|handle, event| {
        if let tauri::RunEvent::Exit = event {
            backend::stop(handle);
        }
    });
}
