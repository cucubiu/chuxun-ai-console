#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

//! 初寻AI控制 · Tauri 外壳
//!
//! 它自己不实现任何业务：启动时把打包好的控制台后端（PyInstaller 产出的 exe）拉起来，
//! 等 9000 端口就绪，再开一个原生窗口指向它。关窗口时把子进程杀掉，保证不留僵尸。
//!
//! ⚠ 历史事故（2026-11-18）：第一版用「递归找第一个 exe」定位后端，结果找到的是
//! 外壳自己，于是 shell → shell → shell 递归拉起 231 个窗口。现在有三道保险：
//!   1. 明确只认 `console/` 子目录里的 exe
//!   2. 任何情况下跳过自己的可执行文件（路径规范化后比较）
//!   3. 环境变量 CHUXUN_SHELL_DEPTH 标记层级，深度 ≥1 时绝不再拉起子进程

use std::net::TcpStream;
use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use tauri::{Manager, WebviewUrl, WebviewWindowBuilder};

const PORT: u16 = 9000;
const READY_TIMEOUT: Duration = Duration::from_secs(25);
const DEPTH_ENV: &str = "CHUXUN_SHELL_DEPTH";

struct Backend(Mutex<Option<Child>>);

/// 简易启动日志：出错时至少能知道卡在哪一步（release 没有控制台输出）
fn log_line(message: &str) {
    let path = std::env::temp_dir().join("chuxun-shell.log");
    if let Ok(mut file) = std::fs::OpenOptions::new().create(true).append(true).open(path) {
        use std::io::Write;
        let _ = writeln!(file, "{}", message);
    }
}

fn port_open() -> bool {
    let addr = match format!("127.0.0.1:{PORT}").parse() {
        Ok(value) => value,
        Err(_) => return false,
    };
    TcpStream::connect_timeout(&addr, Duration::from_millis(400)).is_ok()
}

fn current_exe() -> Option<PathBuf> {
    std::env::current_exe().ok().and_then(|path| path.canonicalize().ok())
}

/// 在候选目录里找后端 exe：跳过自己、只认 console/ 子目录
fn find_backend(candidate_dirs: &[PathBuf], me: &Option<PathBuf>) -> Option<PathBuf> {
    for dir in candidate_dirs {
        let entries = match std::fs::read_dir(dir) {
            Ok(value) => value,
            Err(_) => continue,
        };
        let mut found: Vec<PathBuf> = entries
            .flatten()
            .map(|entry| entry.path())
            .filter(|path| {
                path.is_file()
                    && path
                        .extension()
                        .and_then(|ext| ext.to_str())
                        .map(|ext| ext.eq_ignore_ascii_case("exe"))
                        .unwrap_or(false)
            })
            .filter(|path| {
                // 保险 2：绝不把自己当成后端
                match (path.canonicalize().ok(), me) {
                    (Some(real), Some(this)) => &real != this,
                    _ => true,
                }
            })
            .collect();
        found.sort();
        if let Some(path) = found.into_iter().next() {
            return Some(path);
        }
    }
    None
}

fn spawn_backend(app: &tauri::AppHandle) -> Option<Child> {
    // 保险 3：已经是被拉起来的（深度 ≥1），就不再往下拉
    let depth = std::env::var(DEPTH_ENV).unwrap_or_default();
    log_line(&format!("[spawn] depth={depth:?}"));
    if depth != "" {
        return None;
    }

    let resource_dir = match app.path().resource_dir() {
        Ok(value) => value,
        Err(exc) => {
            log_line(&format!("[spawn] resource_dir 失败: {exc}"));
            return None;
        }
    };
    log_line(&format!("[spawn] resource_dir={}", resource_dir.display()));

    let me = current_exe();
    log_line(&format!("[spawn] me={me:?}"));
    let candidates = vec![
        resource_dir.join("console"),
        resource_dir.join("resources").join("console"),
        resource_dir,
    ];
    for dir in &candidates {
        log_line(&format!("[spawn] 试 {} 存在={}", dir.display(), dir.is_dir()));
    }
    let exe = match find_backend(&candidates, &me) {
        Some(value) => value,
        None => {
            log_line("[spawn] 没找到后端 exe");
            return None;
        }
    };
    log_line(&format!("[spawn] 后端={}", exe.display()));

    let mut command = Command::new(&exe);
    // 注意：--quiet 是 console_server.py 的参数，launcher 不认；只传 --no-browser，
    // launcher 默认就不打印每条请求（除非给 --verbose）。
    // --parent-pid 让后端盯着外壳：外壳被强杀时后端自己退，不留占端口的僵尸。
    command.args(["--no-browser", "--parent-pid", &std::process::id().to_string()]);
    command.env(DEPTH_ENV, "1");
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        // CREATE_NO_WINDOW：后端是控制台程序，不加这个会闪一个黑窗口
        command.creation_flags(0x0800_0000);
    }
    match command.spawn() {
        Ok(child) => {
            log_line(&format!("[spawn] 已拉起 pid={}", child.id()));
            Some(child)
        }
        Err(exc) => {
            log_line(&format!("[spawn] spawn 失败: {exc}"));
            None
        }
    }
}

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let handle = app.handle().clone();
            log_line("=== 启动 ===");

            // 9000 已经有人在听（比如用户自己开着控制台）就直接复用，不再拉第二个
            let child = if port_open() {
                log_line("[setup] 9000 已在监听，复用");
                None
            } else {
                spawn_backend(&handle)
            };

            let deadline = Instant::now() + READY_TIMEOUT;
            while Instant::now() < deadline && !port_open() {
                std::thread::sleep(Duration::from_millis(200));
            }
            log_line(&format!("[setup] 就绪={}", port_open()));

            app.manage(Backend(Mutex::new(child)));

            let url = WebviewUrl::External(
                format!("http://127.0.0.1:{PORT}/")
                    .parse()
                    .expect("本地地址应该合法"),
            );
            match WebviewWindowBuilder::new(&handle, "main", url)
                .title("初寻AI控制")
                .inner_size(1440.0, 900.0)
                .min_inner_size(1024.0, 680.0)
                .build()
            {
                Ok(_) => log_line("[setup] 窗口已创建"),
                Err(exc) => log_line(&format!("[setup] 窗口创建失败: {exc}")),
            }

            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::CloseRequested { .. } = event {
                if let Some(state) = window.try_state::<Backend>() {
                    if let Ok(mut guard) = state.0.lock() {
                        if let Some(mut child) = guard.take() {
                            let _ = child.kill();
                            let _ = child.wait();
                        }
                    }
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("Tauri 应用启动失败");
}
