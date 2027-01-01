//! Inputs and publication for the two external comparisons. Only the complete pair of
//! exports, with the same reference bytes, may be scored by experiment 019.

use std::collections::BTreeMap;
use std::fs;
use std::path::Path;
use std::process::Command;

use serde_json::{Value, json};
use tempfile::NamedTempFile;

use super::{Index, Rules, compare_trees, read_json, stages};

type Queries = BTreeMap<String, Vec<String>>;
const MODES: [(&str, bool); 2] = [("ours", false), ("ours-hidden", true)];

fn text(query: &Value) -> &str {
    query["query"].as_str().filter(|q| !q.trim().is_empty()).expect("empty query")
}

pub(super) fn queries() -> Queries {
    let data = Path::new("experiments/bench/data");
    let mut expected = Queries::new();
    for spec in read_json(&data.join("repos.json")).as_array().unwrap() {
        let repo = spec["name"].as_str().unwrap();
        let rows = read_json(&data.join("annotations").join(format!("{repo}.json")));
        let list = rows.as_array().unwrap();
        assert!(!list.is_empty(), "no queries for {repo}");
        expected.insert(repo.into(), list.iter().map(|row| text(row).to_owned()).collect());
    }
    assert_eq!(expected.len(), 63);
    assert_eq!(expected.values().map(Vec::len).sum::<usize>(), 1251);
    let lines = fs::read_to_string("experiments/005-t3code-evalset/queries.jsonl").unwrap();
    let queries: Vec<_> = lines.lines().map(|row| text(&serde_json::from_str(row).unwrap()).to_owned()).collect();
    assert_eq!(queries.len(), 240);
    expected.insert("t3code".into(), queries);
    expected
}

pub(super) fn check_files(reference: &Value) {
    let files = reference["files"].as_object().expect("missing files");
    assert!(!files.is_empty(), "no reference files");
    for (path, file) in files {
        let chunks = file["chunks"].as_array().expect("missing chunks");
        assert!(!chunks.is_empty(), "no chunks in {path}");
        for row in chunks {
            assert!(row[0].is_u64() && row[1].is_u64() && row[2].is_string(), "invalid chunk in {path}");
        }
        for row in file["definitions"].as_array().expect("missing definitions") {
            assert!(row[0].is_string() && row[1].is_u64(), "invalid definition in {path}");
        }
    }
}

fn check_queries(reference: &Value, expected: &[String]) {
    let rows = reference["queries"].as_array().expect("missing queries");
    assert_eq!(rows.len(), expected.len(), "incomplete query set");
    for (row, query) in rows.iter().zip(expected) {
        assert_eq!(text(row), query);
        assert!(row["files"].is_object() && !row["terms"].is_null(), "missing query features");
        for stage in ["bm25f", "hits"] {
            for hit in row[stage].as_array().expect("missing query results") {
                assert!(hit[0].is_string() && hit[1].is_u64() && hit[2].is_u64() && hit[3].is_number(), "invalid hit");
            }
        }
    }
}

fn publish(path: &Path, bytes: &[u8]) {
    let tmp = NamedTempFile::new_in(path.parent().unwrap()).unwrap();
    fs::write(tmp.path(), bytes).unwrap();
    tmp.persist(path).unwrap();
}

pub(super) fn export(dir: &Path, load: impl FnOnce() -> Queries) {
    let marker = dir.join("queries.sha256");
    let lock = fs::File::open(dir).unwrap();
    lock.try_lock().expect("another query export is running");
    // Invalidate even when the input check or the first index fails.
    publish(&marker, b"");
    let expected = load();
    let mut paths = Vec::new();
    for (scope, hidden) in MODES {
        let folder = dir.join(scope);
        fs::create_dir_all(&folder).unwrap();
        assert!(!folder.is_symlink(), "expected an output directory at {}", folder.display());
        for (name, queries) in &expected {
            let input = format!("reference/{name}.json");
            let reference = read_json(&dir.join(&input));
            check_queries(&reference, queries);
            let root = Path::new(reference["root"].as_str().unwrap()).canonicalize().unwrap();
            let index = Index::in_memory(&Rules::new(&root, hidden)).unwrap();
            let rows: Vec<_> = queries.iter().map(|q| stages(&index, q)).collect();
            let output = format!("{scope}/{name}.json");
            publish(&dir.join(&output), &serde_json::to_vec(&rows).unwrap());
            if !hidden {
                paths.push(input);
            }
            paths.push(output);
        }
        println!("{scope}: {} trees, {} queries", expected.len(), expected.values().map(Vec::len).sum::<usize>());
    }
    let sums = Command::new("sha256sum").args(paths).current_dir(dir).output().unwrap();
    assert!(sums.status.success(), "{sums:?}");
    publish(&marker, &sums.stdout);
}

#[test]
fn pinned_query_sets() {
    assert_eq!(queries().len(), 64);
}

fn fixture() -> (tempfile::TempDir, Value) {
    let tmp = tempfile::tempdir().unwrap();
    let dir = tmp.path();
    fs::create_dir(dir.join("reference")).unwrap();
    fs::create_dir(dir.join("repo")).unwrap();
    fs::write(dir.join("repo/a.txt"), "needle\n").unwrap();
    fs::write(dir.join("stems.txt"), "words word\n").unwrap();
    let reference = json!({
        "root": dir.join("repo"),
        "files": {"a.txt": {"chunks": [[1, 1, ""]], "definitions": []}},
        "queries": (["needle", "nonexistent"].map(|q| json!({"query":q,"terms":{},"bm25f":[],"files":{},"hits":[]})))
    });
    fs::write(dir.join("reference/sample.json"), reference.to_string()).unwrap();
    (tmp, reference)
}

fn sample() -> Queries {
    BTreeMap::from([("sample".into(), vec!["needle".into(), "nonexistent".into()])])
}

#[test]
fn trees_require_stems_and_files() {
    let (tmp, reference) = fixture();
    let dir = tmp.path();
    let check = || compare_trees(dir, &sample());
    check();
    let stems = dir.join("stems.txt");
    fs::remove_file(&stems).unwrap();
    assert!(std::panic::catch_unwind(check).is_err());
    for bad in ["", "  ", "abc", "a "] {
        fs::write(&stems, bad).unwrap();
        assert!(std::panic::catch_unwind(check).is_err());
    }
    fs::write(stems, "words wrong").unwrap();
    check(); // A real difference must remain visible.
    let file = dir.join("reference/sample.json");
    fs::remove_file(&file).unwrap();
    assert!(std::panic::catch_unwind(check).is_err());
    for bad in [json!({}), json!({"a.txt":{"chunks":[],"definitions":[]}}), json!({"a.txt":{"chunks":[[1,1,""]]}})] {
        let mut data = reference.clone();
        data["files"] = bad;
        fs::write(&file, data.to_string()).unwrap();
        assert!(std::panic::catch_unwind(check).is_err());
    }
}

#[test]
fn query_exports_require_both_modes_and_allow_retry() {
    let (tmp, reference) = fixture();
    let dir = tmp.path();
    let file = dir.join("reference/sample.json");
    let marker = dir.join("queries.sha256");
    let stale = dir.join("ours-hidden/sample.json");
    let unrelated = dir.join("ours/notes");
    export(dir, sample);
    fs::write(&unrelated, "keep").unwrap();
    let fail = || {
        assert!(std::panic::catch_unwind(|| export(dir, sample)).is_err());
        assert_eq!(fs::read_to_string(&marker).unwrap(), "");
        assert_eq!(fs::read_to_string(&unrelated).unwrap(), "keep");
    };
    fs::remove_file(&file).unwrap();
    fail();
    let rows = &reference["queries"];
    for bad in [Value::Null, json!([]), json!([rows[0]]), json!([rows[1], rows[0]]), json!([rows[0], rows[0]])] {
        let mut data = reference.clone();
        data["queries"] = bad;
        fs::write(&file, data.to_string()).unwrap();
        fail();
    }
    fs::write(&file, reference.to_string()).unwrap();
    fs::remove_file(&stale).unwrap();
    fs::create_dir(&stale).unwrap();
    fail(); // Interrupt publication after default results have landed.
    fs::remove_dir(&stale).unwrap();
    export(dir, sample);
    assert_eq!(fs::read_to_string(marker).unwrap().lines().count(), 3);
    for (mode, _) in MODES {
        let output = read_json(&dir.join(mode).join("sample.json"));
        assert_eq!(output[0]["query"], "needle");
        assert_eq!(output[1]["hits"], json!([]));
    }
    assert_eq!(fs::read_to_string(unrelated).unwrap(), "keep");
}
