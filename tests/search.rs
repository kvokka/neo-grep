//! `ng search` as a user runs it, on the repo in tests/recipe.

use std::path::Path;
use std::process::{Command, Output};

fn search(args: &[&str]) -> Output {
    let dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/recipe");
    let mut command = Command::new(env!("CARGO_BIN_EXE_ng"));
    // In memory, and no index of this repository in the cache of whoever runs the tests.
    command.env("NG_NO_INDEX", "1").current_dir(dir).arg("search").args(args).output().unwrap()
}

#[test]
fn json_lists_the_best_chunks_first() {
    let out = search(&["--json", "-k", "2", "SessionStore", "repo"]);
    assert!(out.status.success());
    let lines: Vec<serde_json::Value> =
        String::from_utf8(out.stdout).unwrap().lines().map(|line| serde_json::from_str(line).unwrap()).collect();
    assert_eq!(lines.len(), 2);
    assert_eq!(lines[0]["path"], "auth/session_store.py");
    assert_eq!((&lines[0]["start_line"], &lines[0]["end_line"]), (&1.into(), &36.into()));
    assert!(lines[0]["score"].as_f64() > lines[1]["score"].as_f64());
}

#[test]
fn text_shows_the_location_and_the_chunk_with_its_neighbours() {
    let out = search(&["-k", "1", "HttpClient", "repo"]);
    let text = String::from_utf8(out.stdout).unwrap();
    assert!(text.starts_with("web/httpClient.ts:1-35\n1: export interface RetryPolicy {\n2: "), "{text}");
    assert!(text.ends_with("\n35: }\n"), "{text}");
}

#[test]
fn the_number_of_results_can_touch_its_flag_and_a_query_can_look_like_one() {
    let out = search(&["--json", "-k1", "--", "--base-delay", "repo"]);
    let text = String::from_utf8(out.stdout).unwrap();
    assert!(text.starts_with(r#"{"path":"web/httpClient.ts""#) && text.lines().count() == 1, "{text}");
}

#[test]
fn errors_and_empty_results_have_their_exit_codes() {
    assert_eq!(search(&["x", "no/such/dir"]).status.code(), Some(2));
    assert_eq!(search(&[" ", "repo"]).status.code(), Some(2));
    let empty = std::env::temp_dir().join(format!("ng-search-empty-{}", std::process::id()));
    std::fs::create_dir_all(&empty).unwrap();
    assert_eq!(search(&["x", empty.to_str().unwrap()]).status.code(), Some(1));
    std::fs::remove_dir(empty).unwrap();
}

#[test]
fn guessed_names_find_code_that_uses_other_words() {
    let first = |args: &[&str]| {
        let text = String::from_utf8(search(&[&["--json", "-k", "3"], args].concat()).stdout).unwrap();
        serde_json::from_str::<serde_json::Value>(text.lines().next().unwrap_or("{}")).unwrap()["path"].clone()
    };
    let question = "be patient with a peer that is busy";
    assert_ne!(first(&[question, "repo"]), "web/httpClient.ts");
    // One right guess among wrong ones is enough, and an unknown word is no typo of a known one.
    assert_eq!(first(&["--names", "isRetryable\nbackoffPolicy\nzzqueue", question, "repo"]), "web/httpClient.ts");
    assert_eq!(first(&["--names=--wrong\nretry_policy", question, "repo"]), "web/httpClient.ts");
}

#[test]
fn guessed_names_do_not_draw_a_query_away_from_its_own_name() {
    for query in ["SessionStore", "SessionStore: when does an entry expire", "auth.Session"] {
        let plain = search(&["--json", query, "repo"]).stdout;
        assert_ne!(plain, [] as [u8; 0]);
        assert_eq!(search(&["--json", "--names", "isRetryable HttpClient", query, "repo"]).stdout, plain, "{query}");
    }
    let question = "where does an entry expire";
    let plain = search(&["--json", question, "repo"]).stdout;
    assert_eq!(search(&["--json", "--names", "", question, "repo"]).stdout, plain);
    assert_ne!(search(&["--json", "--names", "isRetryable HttpClient", question, "repo"]).stdout, plain);
}
