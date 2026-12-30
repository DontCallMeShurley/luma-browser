//! Offline profile writes. Run only the ignored test in a release build.
use crate::{
    library::{Library, Link},
    profile::{tests::Temp, LiveLibrary},
};
use serde::Serialize;
use serde_json::{json, Value};
use std::{fs, io, path::Path, time::Instant};

const PAIRS: usize = 6;
// Include two previously stored addresses and a nonconsecutive repeat.
const VISITS: [usize; 9] = [400, 401, 42, 402, 400, 403, 404, 97, 405];

fn link(kind: &str, i: usize) -> Link {
    Link {
        title: format!("{kind} {i}"),
        url: format!("https://library-{i}.invalid/{kind}"),
        time: 1_700_000_000 + i as u64,
        folders: if kind == "bookmark" {
            vec!["Reading".into(), format!("Travel {}", i % 48)]
        } else {
            vec![]
        },
        ..Link::default()
    }
}

fn fixture(bookmarks: usize) -> Library {
    Library {
        history: (0..400).rev().map(|i| link("history", i)).collect(),
        stars: (0..bookmarks).map(|i| link("bookmark", i)).collect(),
        pins: (0..8).map(|i| link("pin", i)).collect(),
        show_bar: true,
        ..Library::default()
    }
}

fn check_files(left: &Path, right: &Path) {
    for file in ["library.json", "library.recovery.json"] {
        let a = fs::read(left.join(file)).expect("Missing profile output");
        let b = fs::read(right.join(file)).expect("Missing profile output");
        assert!(!a.is_empty() && a == b, "Profile output differs: {file}");
    }
}

fn timed(work: impl FnOnce() -> (bool, io::Result<()>)) -> f64 {
    let start = Instant::now();
    let (accepted, saved) = work();
    let ms = start.elapsed().as_secs_f64() * 1000.0;
    assert!(accepted, "Fixture visit was rejected");
    saved.expect("Profile save failed");
    assert!(ms > 0.0 && ms.is_finite());
    ms
}

#[derive(Serialize)]
struct Sample {
    pair: usize,
    variant: &'static str,
    first_ms: f64,
    next_ms: [f64; 8],
    subsequent_ms: f64,
    batch_ms: f64,
}

fn sample(pair: usize, variant: &'static str, visits: [f64; VISITS.len()]) -> Sample {
    let first_ms = visits[0];
    let subsequent_ms: f64 = visits[1..].iter().sum();
    Sample {
        pair,
        variant,
        first_ms,
        next_ms: visits[1..].try_into().unwrap(),
        subsequent_ms,
        batch_ms: first_ms + subsequent_ms,
    }
}

fn run_pair(bookmarks: usize, pair: usize) -> [Sample; 2] {
    let (left, right) = (Temp::new(), Temp::new());
    let mut baseline = LiveLibrary::from(fixture(bookmarks));
    let initial = fixture(bookmarks);
    baseline.save(&left.0).unwrap();
    initial.save(&right.0).unwrap();
    check_files(&left.0, &right.0);
    let mut candidate = LiveLibrary::from(initial);
    let mut a = [0.0; VISITS.len()];
    let mut b = [0.0; VISITS.len()];
    let baseline_first = pair % 2 == 1;
    for (step, index) in VISITS.into_iter().enumerate() {
        let mut page = link("history", index);
        page.title = format!("Travel notes \"{step}\" & café");
        page.time = 1_700_001_000 + step as u64;
        let copy = page.clone();
        let old = || {
            (
                baseline.visit(page),
                baseline.save_contiguous_fixture(&left.0),
            )
        };
        let new = || (candidate.visit(copy), candidate.save_visit(&right.0));
        if baseline_first {
            a[step] = timed(old);
            b[step] = timed(new);
            check_files(&left.0, &right.0);
        } else {
            b[step] = timed(new);
            a[step] = timed(old);
            check_files(&right.0, &left.0);
        }
    }
    let mut rows = [sample(pair, "baseline", a), sample(pair, "candidate", b)];
    if !baseline_first {
        rows.reverse();
    }
    rows
}

fn summary(samples: &[Sample], variant: &str) -> Value {
    let stats = |metric: fn(&Sample) -> f64| {
        let mut times: Vec<_> = samples
            .iter()
            .filter(|s| s.variant == variant)
            .map(metric)
            .collect();
        times.sort_unstable_by(f64::total_cmp);
        let mid = (times[PAIRS / 2 - 1] + times[PAIRS / 2]) / 2.0;
        json!({"median": mid, "min": times[0], "max": times[PAIRS - 1]})
    };
    json!({
        "first_ms": stats(|s| s.first_ms),
        "subsequent_ms": stats(|s| s.subsequent_ms),
        "batch_ms": stats(|s| s.batch_ms)
    })
}

fn scenario(bookmarks: usize) -> Value {
    let mut snapshot = fixture(bookmarks);
    snapshot.history.clear();
    let recovery_bytes = serde_json::to_vec(&snapshot).unwrap().len();
    let warmup = run_pair(bookmarks, 0);
    let samples: Vec<_> = (1..=PAIRS)
        .flat_map(|pair| run_pair(bookmarks, pair))
        .collect();
    json!({
        "bookmarks": bookmarks,
        "recovery_bytes": recovery_bytes,
        "verify_buffer_bytes": recovery_bytes.min(crate::profile::VERIFY_BUFFER),
        "warmup": warmup,
        "samples": samples,
        "summary": {
            "baseline": summary(&samples, "baseline"),
            "candidate": summary(&samples, "candidate")
        }
    })
}

#[test]
#[ignore = "explicit release benchmark with temporary on-disk profiles"]
fn paired_visit_saves() {
    let report = json!({
        "pairs": PAIRS,
        "reference": "contiguous writes and full backup reads",
        "candidate": "split writes and bounded backup reads",
        "warmup_pairs": 1,
        "history": 400,
        "pins": 8,
        "show_bar": true,
        "subsequent_visits": VISITS.len() - 1,
        "visit_ids": VISITS,
        "method": concat!(
            "One temporary profile per variant per pair. Both variants use the same cache policy. ",
            "Recovery bytes describe one serialized history-free file. Buffer bytes are the ",
            "candidate's read capacity, not total memory. Each step times visit plus save ",
            "with atomic primary writes and normal recovery checks. An unchanged recovery ",
            "copy need not be rewritten. Order alternates by pair. First visit includes ",
            "any cache initialization. Subsequent and batch times sum eight and nine saves. ",
            "Setup and byte comparisons of both files after each step are untimed. ",
            "Validation reads can warm the filesystem cache. No browser or navigation timing."
        ),
        "scenarios": {"20": scenario(20), "5000": scenario(5000)}
    });
    // Start on a new line even when libtest has already printed the test name.
    println!("\nVISIT_SAVE_MEASUREMENT {report}");
}
