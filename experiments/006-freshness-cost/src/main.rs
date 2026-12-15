//! How much does it cost to learn that an index of a repo is still fresh? See README.md.
use std::path::PathBuf;
use std::sync::Mutex;
use std::time::{Instant, UNIX_EPOCH};

fn median(mut v: Vec<f64>) -> f64 {
    v.sort_by(f64::total_cmp);
    v[v.len() / 2]
}

fn time<T>(runs: usize, mut f: impl FnMut() -> T) -> (f64, T) {
    let mut times = Vec::new();
    let mut last = None;
    for _ in 0..runs {
        let t = Instant::now();
        last = Some(f());
        times.push(t.elapsed().as_secs_f64() * 1e3);
    }
    (median(times), last.unwrap())
}

fn stat_all(paths: &[PathBuf], threads: usize) -> u64 {
    let chunk = paths.len().div_ceil(threads).max(1);
    std::thread::scope(|s| {
        let handles: Vec<_> = paths
            .chunks(chunk)
            .map(|c| {
                s.spawn(move || {
                    let mut acc = 0u64;
                    for p in c {
                        if let Ok(m) = std::fs::symlink_metadata(p) {
                            let mtime = m.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map_or(0, |d| d.as_nanos() as u64);
                            acc = acc.wrapping_add(mtime ^ m.len());
                        }
                    }
                    acc
                })
            })
            .collect();
        handles.into_iter().map(|h| h.join().unwrap()).fold(0, u64::wrapping_add)
    })
}

fn main() {
    let root = std::env::args().nth(1).expect("usage: freshness-cost REPO");
    std::env::set_current_dir(&root).unwrap();
    let runs = 21;

    let (walk_ms, (files, dirs)) = time(runs, || {
        let files = Mutex::new(Vec::new());
        let dirs = Mutex::new(Vec::new());
        ignore::WalkBuilder::new("./").threads(9).build_parallel().run(|| {
            let (files, dirs) = (&files, &dirs);
            let mut local_f = Vec::new();
            let mut local_d = Vec::new();
            struct Flush<'a>(&'a Mutex<Vec<PathBuf>>, Vec<PathBuf>);
            impl Drop for Flush<'_> {
                fn drop(&mut self) {
                    self.0.lock().unwrap().append(&mut self.1);
                }
            }
            let mut ff = Flush(files, std::mem::take(&mut local_f));
            let mut fd = Flush(dirs, std::mem::take(&mut local_d));
            Box::new(move |e| {
                if let Ok(e) = e {
                    match e.file_type() {
                        Some(t) if t.is_file() => ff.1.push(e.into_path()),
                        Some(t) if t.is_dir() => fd.1.push(e.into_path()),
                        _ => {}
                    }
                }
                ignore::WalkState::Continue
            })
        });
        (files.into_inner().unwrap(), dirs.into_inner().unwrap())
    });
    println!("files={} dirs={}", files.len(), dirs.len());
    println!("gitignore-aware parallel walk (ignore crate, 9 threads): {walk_ms:.2} ms");
    for threads in [1, 2, 4, 9] {
        let (ms, _) = time(runs, || stat_all(&files, threads));
        println!("stat all known files, {threads} threads: {ms:.2} ms");
    }
    for threads in [1, 4, 9] {
        let (ms, _) = time(runs, || stat_all(&dirs, threads));
        println!("stat all known dirs, {threads} threads: {ms:.2} ms");
    }
    let mut both = files.clone();
    both.extend(dirs.iter().cloned());
    let (ms, _) = time(runs, || stat_all(&both, 9));
    println!("stat files+dirs, 9 threads: {ms:.2} ms");

    // Cost of loading an index of a given size with plain reads (no mmap).
    let blob = std::env::temp_dir().join("freshness-cost.blob");
    for mb in [1usize, 8, 32, 64] {
        std::fs::write(&blob, vec![7u8; mb << 20]).unwrap();
        let (ms, _) = time(runs, || std::fs::read(&blob).unwrap().len());
        println!("fs::read of a {mb} MB file (page cache warm): {ms:.2} ms");
    }
    {
        use std::os::unix::fs::FileExt;
        let f = std::fs::File::open(&blob).unwrap();
        let mut buf = vec![0u8; 4096];
        let (ms, _) = time(runs, || {
            let mut off = 0u64;
            for i in 0..100u64 {
                off = (off + i * 7919 * 4096) % (60 << 20);
                f.read_exact_at(&mut buf, off).unwrap();
            }
        });
        println!("100 x pread of 4 KB at scattered offsets: {ms:.3} ms");
    }
    let _ = std::fs::remove_file(blob);
}
