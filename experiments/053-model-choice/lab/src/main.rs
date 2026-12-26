//! The last step of `ng search` (src/search/rank.rs) on the dump of dump.patch, with other features and weights.
//!
//! lab053 DUMP TASKS VARIANTS OUT
//!   TASKS     a JSON line per query, in the order of the dump: {"set", "repo", "targets"}
//!   VARIANTS  a JSON line per variant: {"name", "file_vec"?, "path_vec"?, "shimmer"?, "all"?, "hits"?};
//!             a path is a file of f64 per candidate, all: fit all weights too, hits: only the results with the weights of today
//!   OUT       a JSON line per variant: the rows [file, span, lines] with the weights of today, with fitted ones, and the weights

mod rank;

use std::fs;
use std::io::Write;
use std::sync::atomic::{AtomicUsize, Ordering};

use rank::{N, Query, WEIGHTS, load};
use serde_json::{Value, json};

/// Factors of the weights of today for the features of a model.
const FACTORS: [f64; 9] = [0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0];
/// The features of a model: file_vec, path_vec, shimmer.
const OWN: [usize; 3] = [3, 11, 2];
const TREES: [&str; 5] = ["t3code", "juju", "otp", "gravitino", "velox"];

type Row = [f64; 3];

fn parallel<T: Send + Default + Clone>(count: usize, work: impl Fn(usize) -> T + Sync) -> Vec<T> {
    let next = AtomicUsize::new(0);
    let threads = std::thread::available_parallelism().map_or(1, std::num::NonZero::get);
    let mut out = vec![T::default(); count];
    let made: Vec<(usize, T)> = std::thread::scope(|scope| {
        let run = || {
            let mut mine = Vec::new();
            loop {
                let i = next.fetch_add(1, Ordering::Relaxed);
                if i >= count {
                    return mine;
                }
                mine.push((i, work(i)));
            }
        };
        let workers: Vec<_> = (0..threads).map(|_| scope.spawn(run)).collect();
        workers.into_iter().flat_map(|worker| worker.join().unwrap()).collect()
    });
    for (i, value) in made {
        out[i] = value;
    }
    out
}

/// The folds: every tree, and semble's repositories in five.
struct Folds {
    of: Vec<usize>,
    repo: Vec<usize>,
    is_semble: Vec<bool>,
    count: usize,
    repos: usize,
}

impl Folds {
    fn new(tasks: &[Value]) -> Self {
        let mut repos: Vec<&str> = Vec::new();
        let (mut of, mut repo, mut is_semble) = (Vec::new(), Vec::new(), Vec::new());
        for task in tasks {
            let (set, name) = (task["set"].as_str().unwrap(), task["repo"].as_str().unwrap());
            let semble = set == "semble";
            let number = repos.iter().position(|known| *known == name).unwrap_or_else(|| {
                repos.push(name);
                repos.len() - 1
            });
            // By place among the repositories of semble, which are in the order of their names.
            let place = repos[..number].iter().filter(|name| !TREES.contains(name)).count();
            of.push(if semble { 5 + place % 5 } else { TREES.iter().position(|tree| *tree == name).unwrap() });
            repo.push(number);
            is_semble.push(semble);
        }
        Self { of, repo, is_semble, count: 10, repos: repos.len() }
    }

    /// Half semble's mean over repositories, half the mean over the queries of the trees, without the fold `out`.
    fn value(&self, rows: &[Row], out: Option<usize>) -> f64 {
        let (mut sums, mut counts) = (vec![0.0; self.repos], vec![0.0; self.repos]);
        let (mut trees, mut n) = (0.0, 0.0);
        for (i, row) in rows.iter().enumerate().filter(|(i, _)| Some(self.of[*i]) != out) {
            if self.is_semble[i] {
                sums[self.repo[i]] += row[0];
                counts[self.repo[i]] += 1.0;
            } else {
                trees += (row[0] + row[1]) / 2.0;
                n += 1.0;
            }
        }
        let means: Vec<f64> = sums.iter().zip(&counts).filter(|(_, n)| **n > 0.0).map(|(sum, n)| sum / n).collect();
        (means.iter().sum::<f64>() / means.len() as f64 + trees / n) / 2.0
    }
}

fn rows(queries: &[Query], features: &[[f64; N]], weights: &[f64; N]) -> Vec<Row> {
    queries.iter().map(|query| query.score(features, weights)).collect()
}

/// Every weight in steps, from `start`, as long as it helps.
fn climb(queries: &[Query], features: &[[f64; N]], folds: &Folds, out: Option<usize>, start: [f64; N]) -> [f64; N] {
    let value = |weights: &[f64; N]| folds.value(&rows(queries, features, weights), out);
    let (mut best, mut most) = (start, value(&start));
    for step in [1.5, 1.2] {
        for _ in 0..2 {
            let before = most;
            for at in 0..N {
                for factor in [step, 1.0 / step] {
                    let mut tried = best;
                    tried[at] *= factor;
                    let found = value(&tried);
                    if found > most + 1e-5 {
                        (best, most) = (tried, found);
                    }
                }
            }
            if most - before < 1e-4 {
                break;
            }
        }
    }
    best
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let lines = |path: &str| -> Vec<Value> {
        fs::read_to_string(path).unwrap().lines().map(|line| serde_json::from_str(line).unwrap()).collect()
    };
    let tasks = lines(&args[1]);
    let (queries, base) = load(&args[0], &tasks);
    let folds = Folds::new(&tasks);
    let mut out = fs::File::create(&args[3]).unwrap();
    for variant in lines(&args[2]) {
        let mut features = base.clone();
        for (name, at) in [("file_vec", 3), ("path_vec", 11), ("shimmer", 2)] {
            if let Some(path) = variant[name].as_str() {
                let bytes = fs::read(path).unwrap_or_else(|err| panic!("{path}: {err}"));
                assert_eq!(bytes.len(), features.len() * 8, "{path}");
                for (f, x) in features.iter_mut().zip(bytes.as_chunks::<8>().0) {
                    f[at] = f64::from_le_bytes(*x);
                }
            }
        }
        if variant["hits"] == true {
            let hits: Vec<_> = queries.iter().map(|query| query.places(&features, &WEIGHTS)).collect();
            writeln!(out, "{}", json!({"name": variant["name"], "hits": hits})).unwrap();
            continue;
        }
        let grid: Vec<[f64; N]> = (0..FACTORS.len().pow(3))
            .map(|i| {
                let mut weights = WEIGHTS;
                for (k, at) in OWN.iter().enumerate() {
                    weights[*at] *= FACTORS[i / FACTORS.len().pow(k as u32) % FACTORS.len()];
                }
                weights
            })
            .collect();
        let all: Vec<Vec<Row>> = parallel(grid.len(), |i| rows(&queries, &features, &grid[i]));
        let best = |out: Option<usize>| {
            let values: Vec<f64> = all.iter().map(|rows| folds.value(rows, out)).collect();
            (0..grid.len()).max_by(|a, b| values[*a].total_cmp(&values[*b])).unwrap()
        };
        let chosen: Vec<usize> = (0..folds.count).map(|fold| best(Some(fold))).collect();
        let fitted: Vec<Row> = folds.of.iter().enumerate().map(|(i, fold)| all[chosen[*fold]][i]).collect();
        let whole = best(None);
        let own = |weights: &[f64; N]| OWN.map(|at| weights[at] / WEIGHTS[at]);
        let mut result = json!({
            "name": variant["name"], "today": rows(&queries, &features, &WEIGHTS), "fitted": fitted,
            "folds": chosen.iter().map(|i| own(&grid[*i])).collect::<Vec<_>>(), "whole": own(&grid[whole]), "on_whole": all[whole],
        });
        if variant["all"] == true {
            let starts: Vec<usize> = chosen.iter().copied().chain([whole]).collect();
            let found = parallel(starts.len(), |fold| {
                climb(&queries, &features, &folds, (fold < folds.count).then_some(fold), grid[starts[fold]]).to_vec()
            });
            let rows: Vec<Row> = folds.of.iter().enumerate().map(|(i, fold)| {
                queries[i].score(&features, found[*fold].as_slice().try_into().unwrap())
            }).collect();
            result["all"] = json!(rows);
            result["all_weights"] = json!(found);
        }
        writeln!(out, "{result}").unwrap();
        eprintln!("{} own weights x {:?}", variant["name"], own(&grid[whole]));
    }
}
