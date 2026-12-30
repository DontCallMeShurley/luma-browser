#![cfg_attr(target_os = "windows", windows_subsystem = "windows")]
mod bookmark_html;
mod bookmark_transfer;
mod bookmarks;
mod i18n;
mod library;
mod page_history;
mod page_qr;
mod profile;
mod reading;
mod recent;
mod session;
mod shell;
mod site_search;
mod smoke;
mod tab_order;
mod tab_state;
mod unload;
#[cfg(test)]
mod visit_bench;
#[cfg(any(windows, test))]
mod visit_check;

#[cfg(windows)]
include!("windows.rs");

#[cfg(any(not(windows), test))]
mod desktop;
#[cfg(all(not(windows), not(test)))]
fn main() {
    std::process::exit(desktop::run());
}
