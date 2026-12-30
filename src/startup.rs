//! Optional timing of the first page in isolated Windows benchmarks.
use super::*;
use std::{collections::BTreeMap, time::Instant};

struct Timeline {
    origin: Instant,
    phases: BTreeMap<&'static str, f64>,
    tabs: Vec<(u64, &'static str, f64)>,
}

thread_local! {
    static TIMELINE: RefCell<Option<Timeline>> = const { RefCell::new(None) };
}

pub fn port() -> Option<u16> {
    std::env::args_os()
        .filter_map(|a| a.to_str()?.strip_prefix("--benchmark-port=")?.parse().ok())
        .find(|port| *port >= 1024)
}

fn slot<'a>(mut slots: impl Iterator<Item = &'a str>, benchmark: bool) -> Outcome<Option<&'a str>> {
    let Some(name) = slots.next() else {
        return Ok(None);
    };
    if !benchmark
        || slots.next().is_some()
        || name.len() != 16
        || !name
            .bytes()
            .all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))
    {
        return Err("Invalid isolated benchmark slot".into());
    }
    Ok(Some(name))
}

pub fn test_dir(origin: Instant) -> Outcome<PathBuf> {
    let benchmark = port().is_some();
    let args: Vec<_> = std::env::args_os().collect();
    let slots = args
        .iter()
        .filter_map(|a| a.to_str()?.strip_prefix("--benchmark-slot="));
    let name = slot(slots, benchmark)?
        .map(str::to_owned)
        .unwrap_or_else(|| std::process::id().to_string());
    if benchmark {
        TIMELINE.with(|cell| {
            *cell.borrow_mut() = Some(Timeline {
                origin,
                phases: BTreeMap::new(),
                tabs: Vec::new(),
            })
        });
    }
    Ok(std::env::temp_dir().join(format!("LumaCheck-{name}")))
}

pub fn mark(key: &'static str) {
    TIMELINE.with(|cell| {
        if let Some(Timeline { origin, phases, .. }) = cell.borrow_mut().as_mut() {
            phases
                .entry(key)
                .or_insert_with(|| origin.elapsed().as_secs_f64() * 1000.0);
        }
    });
}

// The memory fixture creates seven pages in order. Keep events in memory
// until shutdown, so logging does not compete with loading the next page.
pub fn mark_tab(id: u64, phase: &'static str) {
    TIMELINE.with(|cell| {
        if let Some(t) = cell.borrow_mut().as_mut() {
            if t.tabs.len() < 32 {
                t.tabs
                    .push((id, phase, t.origin.elapsed().as_secs_f64() * 1000.0));
            }
        }
    })
}

pub fn save(dir: &Path) -> Outcome<()> {
    if let Some(timeline) = TIMELINE.with(|cell| cell.take()) {
        if !timeline.tabs.is_empty() {
            fs::write(
                dir.join("benchmark-open-tabs.json"),
                serde_json::to_vec(&timeline.tabs)?,
            )?;
        }
        fs::write(
            dir.join("benchmark-phases.json"),
            serde_json::to_vec(&timeline.phases)?,
        )?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn restrict_reuse_to_one_isolated_benchmark_slot() {
        let id = "aabbeeff12345678";
        assert_eq!(slot([id].into_iter(), true).unwrap(), Some(id));
        assert!(slot([id].into_iter(), false).is_err());
        assert!(slot([id, id].into_iter(), true).is_err());
        for bad in [
            "",
            ".",
            "aaaaaaaaaaaaaaaaa",
            "AABBeeff12345678",
            "../aeeff12345678",
            "xabbeeff12345678",
        ] {
            assert!(slot([bad].into_iter(), true).is_err());
        }
    }
    #[test]
    fn duplicate_events_keep_the_first_timestamp() {
        TIMELINE.with(|cell| {
            *cell.borrow_mut() = Some(Timeline {
                origin: Instant::now(),
                phases: BTreeMap::from([("page_complete", 0.0)]),
                tabs: Vec::new(),
            })
        });
        mark("page_complete");
        mark("shell_layout");
        let timeline = TIMELINE.with(|cell| cell.take()).unwrap();
        assert_eq!(timeline.phases["page_complete"], 0.0);
        assert!(timeline.phases["shell_layout"] >= 0.0);
    }
}
