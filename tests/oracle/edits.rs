use super::*;

/// One change on disk, and whether the index still answers after it.
type Edit = (&'static str, bool, fn(&Fixture));

const EDITS: &[Edit] = &[
    ("modify a file", true, |f| {
        f.write("src/a.rs", "changed\nneedle here\n");
    }),
    ("modify with the same size and time", true, |f| {
        f.write("b.txt", "noodle\n");
        set_old(&f.root.join("b.txt"));
    }),
    ("replace with the same size and time", true, |f| {
        f.write("../new", "needle\n");
        set_old(&f.root.join("../new"));
        fs::rename(f.root.join("../new"), f.root.join("b.txt")).unwrap();
    }),
    ("create files", true, |f| {
        f.write("src/new.rs", "needle\n").write("src/.new.rs", "needle\n").write("src/new.log", "needle\n");
    }),
    ("create directories", true, |f| {
        f.write("fresh/deep/x.rs", "needle\n").write("fresh/skip/x.rs", "needle\n").write("fresh/.h/x.rs", "needle\n");
    }),
    ("delete a file", true, |f| fs::remove_file(f.root.join("src/b.ts")).unwrap()),
    ("delete a directory", true, |f| fs::remove_dir_all(f.root.join("docs")).unwrap()),
    ("rename a file", true, |f| fs::rename(f.root.join("src/a.rs"), f.root.join("src/z.rs")).unwrap()),
    ("rename a file to a skipped name", true, |f| {
        fs::rename(f.root.join("src/z.rs"), f.root.join("src/z.log")).unwrap();
    }),
    ("rename a directory", true, |f| fs::rename(f.root.join("src/deep"), f.root.join("moved")).unwrap()),
    ("replace a directory, same time", true, |f| {
        fs::rename(f.root.join("moved"), f.root.join("../away")).unwrap();
        f.write("moved/other.rs", "needle\n");
        set_old(&f.root.join("moved"));
    }),
    ("replace a file by a symlink", true, |f| {
        fs::rename(f.root.join("b.txt"), f.root.join("../alt")).unwrap();
        symlink("../alt", f.root.join("b.txt")).unwrap();
    }),
    ("replace a file by a directory", true, |f| {
        fs::remove_file(f.root.join("bom.txt")).unwrap();
        f.write("bom.txt/inside.txt", "needle\n");
    }),
    ("edit an ignore file", false, |f| {
        f.write(".ignore", "big.txt\n");
    }),
    ("edit an ignore file, same size and time", false, |f| {
        f.write(".ignore", "bom.txt\n");
        set_old(&f.root.join(".ignore"));
    }),
    ("add a .gitignore below", false, |f| {
        f.write("src/.gitignore", "*.rs\n");
    }),
    ("remove a .gitignore below", false, |f| fs::remove_file(f.root.join("src/.gitignore")).unwrap()),
    ("add an .rgignore below", false, |f| {
        f.write("src/.rgignore", "*.rs\n");
    }),
    ("remove an .rgignore below", false, |f| fs::remove_file(f.root.join("src/.rgignore")).unwrap()),
    ("remove the .ignore", false, |f| fs::remove_file(f.root.join(".ignore")).unwrap()),
    ("remove the .gitignore", false, |f| fs::remove_file(f.root.join(".gitignore")).unwrap()),
    ("add the .gitignore", false, |f| {
        f.write(".gitignore", "*.txt\n");
    }),
    ("edit the exclude file", false, |f| {
        f.write(".git/info/exclude", "moved/\n");
    }),
    ("remove the exclude file", false, |f| fs::remove_file(f.root.join(".git/info/exclude")).unwrap()),
    ("add the exclude file", false, |f| {
        f.write(".git/info/exclude", "src/\n");
    }),
    ("edit the exclude file below", false, |f| {
        f.write("nested/.git/info/exclude", "n.txt\n");
    }),
    ("edit the ignore file above", false, |f| {
        f.write("../.ignore", "other\n");
    }),
    ("remove the ignore file above", false, |f| fs::remove_file(f.root.join("../.ignore")).unwrap()),
    ("add an ignore file above", false, |f| {
        f.write("../.rgignore", "outer.txt\n");
    }),
    ("edit the global rules", false, |f| {
        f.write("../home/.config/git/ignore", "*.rs\n");
    }),
    ("remove the global rules", false, |f| fs::remove_file(f.root.join("../home/.config/git/ignore")).unwrap()),
    ("point git to other global rules", false, |f| {
        f.write("../home/other", "outer.txt\n");
        f.write("../home/.gitconfig", format!("[core]\nexcludesFile = {}\n", f.root.join("../home/other").display()));
    }),
    ("add a repository boundary", false, |f| fs::create_dir(f.root.join("moved/.git")).unwrap()),
    ("remove a repository boundary", false, |f| fs::remove_dir_all(f.root.join("nested/.git")).unwrap()),
    ("replace a directory by a symlink", false, |f| {
        fs::rename(f.root.join("moved"), f.root.join("../moved")).unwrap();
        symlink("../moved", f.root.join("moved")).unwrap();
    }),
];

/// The same for changes that only `--hidden` sees.
const HIDDEN_EDITS: &[Edit] = &[
    ("modify a hidden file", true, |f| {
        f.write(".secret/f.rs", "changed\nneedle here\n");
    }),
    ("modify a hidden file with the same size and time", true, |f| {
        f.write(".secret/deep/f.ts", "noodle\n");
        set_old(&f.root.join(".secret/deep/f.ts"));
    }),
    ("create hidden files", true, |f| {
        f.write(".secret/new.rs", "needle\n").write(".secret/.new.rs", "needle\n").write(".secret/new.log", "needle\n");
    }),
    ("create hidden directories", true, |f| {
        f.write(".fresh/deep/x.rs", "needle\n")
            .write(".fresh/skip/x.rs", "needle\n")
            .write(".fresh/.h/x.rs", "needle\n");
        f.write(".secret/fresh/x.rs", "needle\n").write("visible/.fresh/x.rs", "needle\n");
    }),
    ("what git does", true, |f| {
        f.write(".git/index", "DIRC\0needle\n")
            .write(".git/HEAD", "needle\n")
            .write(".git/objects/ef/01", "\0needle\n");
        fs::remove_file(f.root.join(".git/objects/ab/cd")).unwrap();
        fs::remove_dir(f.root.join(".git/objects/ab")).unwrap();
        f.write(".git/logs/HEAD", "noodle\nneedle\n");
    }),
    ("delete a hidden file", true, |f| fs::remove_file(f.root.join("src/.cfg/f.rs")).unwrap()),
    ("rename a hidden directory", true, |f| {
        fs::rename(f.root.join(".github"), f.root.join(".gitlab")).unwrap();
    }),
    ("show a hidden directory", true, |f| fs::rename(f.root.join(".gitlab"), f.root.join("shown")).unwrap()),
    ("hide a directory", true, |f| fs::rename(f.root.join("docs"), f.root.join(".docs")).unwrap()),
    ("delete a hidden directory", true, |f| fs::remove_dir_all(f.root.join(".secret/deep")).unwrap()),
    ("edit a hidden ignore file, same size and time", false, |f| {
        f.write(".secret/.gitignore", "big.txt\n");
        set_old(&f.root.join(".secret/.gitignore"));
    }),
    ("add an ignore file in a hidden directory", false, |f| {
        f.write("src/.cfg/.ignore", "skipped.rs\n");
    }),
    ("remove an ignore file in a hidden directory", false, |f| {
        fs::remove_file(f.root.join("src/.cfg/.ignore")).unwrap();
    }),
    ("add an ignore file in .git", false, |f| {
        f.write(".git/.rgignore", "logs/\n");
    }),
    ("replace a hidden directory by a symlink", false, |f| {
        fs::rename(f.root.join("src/.cfg"), f.root.join("../cfg")).unwrap();
        symlink("../../cfg", f.root.join("src/.cfg")).unwrap();
    }),
];

/// The same for changes that only `-u` sees.
const IGNORED_EDITS: &[Edit] = &[
    ("modify an ignored file", true, |f| {
        f.write("skip/f.rs", "changed\nneedle here\n");
    }),
    ("modify an ignored file with the same size and time", true, |f| {
        f.write("skip/deep/x.log", "noodle\n");
        set_old(&f.root.join("skip/deep/x.log"));
    }),
    ("create ignored files", true, |f| {
        f.write("skip/new.rs", "needle\n").write("skip/.new.rs", "needle\n").write("skip/new/a/b.rs", "needle\n");
        f.write("skip/.new/b.rs", "needle\n");
    }),
    ("create an ignored directory", true, |f| {
        f.write("docs/skip/x.rs", "needle\n").write(".secret/deep/skip/.h/x.rs", "needle\n");
    }),
    ("edit an ignore file in an ignored directory", true, |f| {
        f.write("skip/.gitignore", "*\n").write("skip/deep/.ignore", "*\n");
    }),
    ("delete an ignored directory", true, |f| fs::remove_dir_all(f.root.join("skip/deep")).unwrap()),
    ("rename an ignored directory", true, |f| {
        fs::rename(f.root.join("src/skip"), f.root.join("src/seen")).unwrap();
    }),
    ("ignore a directory by its name", true, |f| fs::rename(f.root.join("docs"), f.root.join("docs.log")).unwrap()),
    ("replace an ignored directory by a symlink", false, |f| {
        fs::rename(f.root.join("skip/.h"), f.root.join("../h")).unwrap();
        symlink("../../h", f.root.join("skip/.h")).unwrap();
    }),
];

const AFTER_EDIT: &[&str] = &[
    "needle",
    "noodle",
    "-t rust needle",
    "-g *.log needle",
    "-g !*.rs needle",
    "needle src",
    "--files",
    "--files -g *.rs",
];

/// Which searches see the edit.
#[derive(Clone, Copy, PartialEq)]
enum Seen {
    Always,
    WithHidden,
    WithIgnored,
}

fn edit_and_compare(fixture: &Fixture, (what, stays, edit): &Edit, seen: Seen) {
    edit(fixture);
    let scopes = [
        ("", seen == Seen::Always),
        ("--hidden ", seen != Seen::WithIgnored),
        ("-u ", seen != Seen::WithHidden),
        ("-uu ", true),
    ];
    for (scope, sees) in scopes {
        for args in AFTER_EDIT {
            let args = format!("{scope}{args}");
            // The search in `src` does not see a change elsewhere, and only `-u` finds it there once a rule skips it.
            let indexed = compare(fixture, "", &args, what);
            assert!(
                indexed == (*stays || !sees)
                    || args.ends_with("src") && (seen != Seen::Always || scope.starts_with("-u")),
                "{what}: {args}: whether the index answered"
            );
        }
        compare(fixture, "", &format!("{scope}-g moved needle"), what);
        compare(fixture, "src", &format!("{scope}needle"), what);
        compare(fixture, "", &format!("{scope}needle .secret"), what);
        compare(fixture, "", &format!("{scope}needle skip"), what);
    }
    for args in ["--hidden -g !.git needle", "--hidden -g .fresh needle", "-u -g !skip needle", "-g .h needle .secret"]
    {
        compare(fixture, "", args, what);
    }
}

#[test]
fn follows_every_change_on_disk() {
    if !has_rg() {
        return;
    }
    for (name, edits, seen) in [
        ("edits", EDITS, Seen::Always),
        ("edits-hidden", HIDDEN_EDITS, Seen::WithHidden),
        ("edits-ignored", IGNORED_EDITS, Seen::WithIgnored),
    ] {
        let fixture = tree(name);
        for edit in edits {
            fixture.index_all();
            for args in [&["needle"][..], &["--hidden", "needle"], &["-uu", "needle"]] {
                let before = fixture.ng(args);
                assert!(before.indexed, "before: {}\n{}", edit.0, before.stderr);
            }
            edit_and_compare(&fixture, edit, seen);
        }
    }
}

#[test]
fn follows_many_changes_on_one_index() {
    if !has_rg() {
        return;
    }
    let fixture = tree("edits-together");
    fixture.index_all();
    for (edits, seen) in [(IGNORED_EDITS, Seen::WithIgnored), (HIDDEN_EDITS, Seen::WithHidden), (EDITS, Seen::Always)] {
        // `docs` is gone by then.
        let possible = |(what, stays, _): &&Edit| {
            *stays && (seen != Seen::Always || *what != "delete a directory") && *what != "hide a directory"
        };
        for edit in edits.iter().filter(possible) {
            edit_and_compare(&fixture, edit, seen);
        }
    }
}
