use super::*;
use crate::litquery::LitQuery;

/// Files with an old modification time: a file written now counts as changed, and the search would find it even if
/// the index had lost it.
fn temp_repo(name: &str) -> (tempfile::TempDir, PathBuf) {
    let dir = tempfile::Builder::new().prefix(name).tempdir().unwrap();
    let root = dir.path().join("root");
    std::fs::create_dir_all(root.join("src/deep")).unwrap();
    std::fs::write(root.join("src/a.rs"), "fn useEffect() {}\n").unwrap();
    std::fs::write(root.join("src/deep/b.rs"), "const KELVIN: &str = \"\u{212A}iss\";\n").unwrap();
    std::fs::write(root.join("c.txt"), "nothing here\0useEffect after a NUL byte\n").unwrap();
    std::fs::write(root.join("utf16.txt"), [0xFF, 0xFE, b'u', 0, b's', 0, b'e', 0]).unwrap();
    for path in ["src/a.rs", "src/deep/b.rs", "c.txt", "utf16.txt", "src/deep", "src", ""] {
        age(&root.join(path));
    }
    (dir, root)
}

fn age(path: &Path) {
    let old = std::time::UNIX_EPOCH + std::time::Duration::from_secs(1_000_000_000);
    File::open(path).unwrap().set_modified(old).unwrap();
}

fn open(root: &Path) -> Index {
    // The change time cannot be set, only outwaited.
    std::thread::sleep(std::time::Duration::from_nanos(2 * TICK_NS));
    let at = root.with_extension("idx");
    build(root, &at).unwrap();
    let index = Index::open(root, &at).unwrap().unwrap();
    std::fs::remove_file(&at).unwrap();
    index
}

fn names(index: &Index, ids: impl IntoIterator<Item = u32>) -> Vec<String> {
    let mut names: Vec<_> = ids.into_iter().map(|id| index.files.path(id).to_owned()).collect();
    names.sort_unstable();
    names
}

fn literal(index: &Index, literal: &str) -> Option<Vec<String>> {
    let ids = index.candidates(&LitQuery::Lit(literal.into())).unwrap();
    ids.map(|ids| names(index, ids))
}

#[test]
fn literal_candidates_fold_case_and_stop_at_nul() {
    let (_dir, root) = temp_repo("literal");
    let index = open(&root);
    assert_eq!(literal(&index, "useeffect").unwrap(), ["src/a.rs"]);
    assert_eq!(literal(&index, "kiss").unwrap(), ["src/deep/b.rs"]);
    assert_eq!(literal(&index, "zzzz").unwrap(), [""; 0]);
    assert_eq!(literal(&index, "ab"), None);
    assert_eq!(
        index.candidates(&LitQuery::NonAscii).unwrap().map(|ids| names(&index, ids)).unwrap(),
        ["src/deep/b.rs"]
    );
    let always = (0..index.len).filter(|id| is_unknown(index.files.flags(*id), false));
    assert_eq!(names(&index, always), ["utf16.txt"]);
}

#[test]
fn trigrams_between_two_chunks() {
    let (_dir, root) = temp_repo("chunks");
    for cut in 0..12 {
        // The end of a chunk cuts this at every place.
        let text = format!("{}ab\u{212A}\u{17F}cd\n", "x".repeat((256 << 10) - cut));
        std::fs::write(root.join(format!("src/{cut:02}")), text).unwrap();
    }
    let expected: Vec<String> = (0..12).map(|cut| format!("src/{cut:02}")).collect();
    assert_eq!(literal(&open(&root), "xabkscd").unwrap(), expected);
}

/// What is outside of the searched directory does not count, except for the rules on the way to it.
#[test]
fn delta_of_one_directory() {
    let (_dir, root) = temp_repo("below");
    std::fs::create_dir_all(root.join("other")).unwrap();
    std::fs::write(root.join("other/.ignore"), "x\n").unwrap();
    for path in ["other/.ignore", "other", ""] {
        age(&root.join(path));
    }
    let index = open(&root);
    std::fs::write(root.join("other/.ignore"), "y\n").unwrap();
    std::fs::write(root.join("c.txt"), "changed\n").unwrap();
    std::fs::write(root.join("src/a.rs"), "changed\n").unwrap();
    assert!(index.delta().is_none());
    let files: Vec<u32> = index.files.below("src").collect();
    let delta = index.delta_below(&["src"], &files).unwrap();
    assert_eq!(names(&index, delta.changed.into_keys()), ["src/a.rs"]);
    let delta = index.delta_below(&["src"], &[]).unwrap();
    assert!(delta.changed.is_empty(), "a file that is searched anyway needs no look");
    std::fs::write(root.join(".ignore"), "src/a.rs\n").unwrap();
    assert!(index.delta_below(&["src"], &files).is_none());
}

#[test]
fn delta_sees_modified_removed_and_added_files() {
    let (_dir, root) = temp_repo("delta");
    let index = open(&root);
    let delta = index.delta().unwrap();
    assert!(delta.changed.is_empty() && delta.gone.is_empty() && delta.added.is_empty(), "{delta:?}");

    std::fs::write(root.join("src/a.rs"), "fn changed_and_longer() {}\n").unwrap();
    std::fs::remove_file(root.join("c.txt")).unwrap();
    std::fs::write(root.join("src/deep/new.rs"), "new\n").unwrap();
    std::fs::write(root.join("src/deep/.hidden.rs"), "new\n").unwrap();
    std::fs::create_dir_all(root.join("fresh/.hidden")).unwrap();
    std::fs::write(root.join("fresh/x.rs"), "x\n").unwrap();
    let delta = index.delta().unwrap();
    assert_eq!(names(&index, delta.changed.into_keys()), ["src/a.rs"]);
    assert_eq!(names(&index, delta.gone), ["c.txt"]);
    let added = [("fresh/x.rs", 0), ("src/deep/.hidden.rs", FLAG_HIDDEN), ("src/deep/new.rs", 0)];
    assert_eq!(delta.added, added.map(|(path, flags)| (path.to_owned(), flags)));
    assert_eq!(delta.pruned, [("fresh/.hidden".to_owned(), FLAG_HIDDEN)]);

    std::fs::write(root.join(".ignore"), "fresh/\n").unwrap();
    assert!(index.delta().is_none(), "a new ignore file can hide any file below it");
}

#[test]
fn records_why_a_file_is_skipped() {
    let (_dir, root) = temp_repo("flags");
    std::fs::write(root.join(".ignore"), "c.txt\n/src/deep/\n").unwrap();
    std::fs::write(root.join(".hidden.rs"), "").unwrap();
    let index = open(&root);
    let flags: Vec<_> = index.files.iter().map(|file| (file.path, file.flags & !(FLAG_ALWAYS | FLAG_BINARY))).collect();
    let expected = [
        (".hidden.rs", FLAG_HIDDEN),
        (".ignore", FLAG_HIDDEN),
        ("c.txt", FLAG_IGNORED),
        ("src/a.rs", 0),
        ("utf16.txt", 0),
    ];
    assert_eq!(flags, expected);
    assert_eq!(index.pruned.iter().map(|dir| dir.path).collect::<Vec<_>>(), ["src/deep"]);
}

/// A damaged index must give the right answer or none. Every byte is damaged once, and every length is tried.
#[test]
fn damage_never_changes_an_answer() {
    let (_dir, root) = temp_repo("damage");
    std::fs::remove_file(root.join("src/a.rs")).unwrap();
    std::fs::write(root.join("src/a.rs"), "abc abd\n").unwrap();
    let sound = open(&root);
    let at = root.with_extension("idx");
    build(&root, &at).unwrap();
    let bytes = std::fs::read(&at).unwrap();
    let answers = |index: &Index| {
        ["abc", "abd", "kiss", "zzz", "nothing here"]
            .map(|text| index.candidates(&LitQuery::Lit(text.into())).map_err(|err| err.to_string()))
    };
    let expected = answers(&sound);
    let mut used = 0;
    let mut check = |bytes: &[u8], what: &str| {
        std::fs::write(&at, bytes).unwrap();
        let Ok(Some(index)) = Index::open(&root, &at) else { return };
        used += 1;
        let paths = |index: &Index| index.files.iter().map(|file| file.path.to_owned()).collect::<Vec<_>>();
        assert_eq!(paths(&index), paths(&sound), "{what}");
        for (answer, expected) in answers(&index).iter().zip(&expected) {
            assert!(answer.is_err() || answer == expected, "{what}: {answer:?} instead of {expected:?}");
        }
    };
    for at in 0..bytes.len() {
        let mut damaged = bytes.clone();
        damaged[at] ^= 1 << (at % 8);
        check(&damaged, &format!("bit flip in byte {at}"));
        damaged[at] = !bytes[at];
        check(&damaged, &format!("byte {at} inverted"));
    }
    for len in 0..bytes.len() {
        check(&bytes[..len], &format!("cut to {len} bytes"));
    }
    // A wrong length in a header whose own sum is right.
    for field in (8..HEADER_LEN - 8).step_by(8) {
        let old = u64::from_le_bytes(bytes[field..field + 8].try_into().unwrap());
        for value in [0, old.wrapping_sub(1), old + 1, old + (1 << 30), u64::MAX / ROW as u64, u64::MAX] {
            let mut damaged = bytes.clone();
            damaged[field..field + 8].copy_from_slice(&value.to_le_bytes());
            let sum = checksum(0, &damaged[..HEADER_LEN - 8]);
            damaged[HEADER_LEN - 8..HEADER_LEN].copy_from_slice(&sum.to_le_bytes());
            check(&damaged, &format!("{value} at {field}"));
        }
    }
    assert!(used > 0, "damage in the dictionary or the postings shows only when they are read");
    std::fs::remove_file(&at).unwrap();
}

#[test]
fn a_wrong_posting_is_not_trusted() {
    let mut pos = 0;
    assert_eq!(read_varint(&[0xff, 0xff, 0xff, 0xff, 0x0f], &mut pos), Some(u32::MAX));
    assert_eq!(read_varint(&[0xff, 0xff, 0xff, 0xff, 0x1f], &mut 0), None, "more than 32 bits");
    assert_eq!(read_varint(&[0x80; 6], &mut 0), None, "more than 5 bytes");
    assert_eq!(read_varint(&[0x80], &mut 0), None, "cut short");
}

#[test]
fn one_build_at_a_time() {
    let dir = tempfile::tempdir().unwrap();
    let at = dir.path().join("cache/test.idx");
    let acquire = || lock(dir.path(), &at, true).unwrap();
    let held = acquire();
    assert!(held.is_some() && acquire().is_none());
    drop(held);
    assert!(acquire().is_some(), "a lock file without an owner does not block");
}

#[test]
fn global_rules_that_depend_on_the_current_directory() {
    for (rule, cwd, expected) in [
        ("*.log", "src", true),
        ("# a/b", "src", true),
        ("tmp/", "src", true),
        ("**/node_modules/", "src", true),
        ("**/.claude/settings.json", "src", true),
        ("**/a/b", "x/a", false),
        ("**/a/b", "a/x", true),
        ("**/a/b/c", "x/a/b", false),
        ("**/a/*/c", "x/a/b", false),
        ("**/a/b/c", "x/b", true),
        ("**/a/**", "a/x", false),
        ("**/a/**/c", "a/x", false),
        ("**/*/b", "src", false),
        ("**/a/", "x/a", true),
        ("/tmp", "src", true),
        ("/there", "src", false),
        ("there/b", "src", true),
        ("there/*.b", "src", false),
        ("a/b", "src", true),
        ("a/b", "a/src", false),
        ("a/b", "src/a", true),
        ("!there/", "src", true),
        ("!/there/", "src", false),
        (".claude/worktrees/", "src", true),
        ("a*/b", "src", false),
    ] {
        assert_eq!(is_cwd_free(rule, cwd, |name| name == "there"), expected, "{rule} in {cwd}");
    }
}

#[test]
fn a_substituted_temporary_file_is_never_published_or_removed() {
    for fail in [false, true] {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("index");
        std::fs::write(&path, "old").unwrap();
        let mut substitute = PathBuf::new();
        let result = publish(&path, |_| {
            let name = std::fs::read_dir(dir.path()).unwrap().map(|e| e.unwrap().path()).find(|p| p != &path).unwrap();
            std::fs::rename(&name, dir.path().join("moved"))?;
            std::fs::write(&name, "unrelated")?;
            substitute = name;
            if fail { Err(io::Error::other("write failed")) } else { Ok(()) }
        });
        let error = result.unwrap_err();
        assert!(error.to_string().contains("temporary index was replaced"));
        if fail {
            assert_eq!(error.kind(), io::ErrorKind::Other);
            assert!(error.to_string().contains("write failed"));
        }
        assert_eq!(std::fs::read(&path).unwrap(), b"old");
        assert_eq!(std::fs::read(&substitute).unwrap(), b"unrelated");
        publish(&path, |mut file| std::io::Write::write_all(&mut file, b"new")).unwrap();
        assert_eq!(std::fs::read(path).unwrap(), b"new");
        assert_eq!(std::fs::read(substitute).unwrap(), b"unrelated");
    }
}
