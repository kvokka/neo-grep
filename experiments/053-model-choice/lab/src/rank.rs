//! One query: its candidates, the order of the results, and their NDCG@10 as experiments/bench has it.

use std::collections::BTreeMap;
use std::fs;
use std::ops::Range;

use serde_json::{Value, json};

pub const N: usize = 14;
/// src/search/recipe.rs, in the order of `Features`.
pub const WEIGHTS: [f64; N] =
    [1.24, 2.68, 3.43, 2.54, 2.65, 2.12, -3.88, 1.86, -0.91, -1.89, 4.08, 1.59, -4.16, 3.0];
const GAP: f64 = 3.0;
const CONTEXT: u32 = 40;
const K: usize = 10;

struct File {
    path: String,
    gain: (f64, f64),
    order: Vec<usize>,
    chunks: Vec<(u32, u32)>,
}

struct Target {
    /// Per candidate, whether it is the file of the target.
    is_file: Vec<bool>,
    lines: Option<(u32, u32)>,
    grade: f64,
    /// Of the target's file among all of them.
    file: usize,
}

pub struct Query {
    /// Its candidates in the list of all features.
    at: usize,
    files: Vec<File>,
    targets: Vec<Target>,
    /// The best grade of every file.
    grades: Vec<f64>,
    is_semble: bool,
}

pub struct Hit {
    file: usize,
    first: u32,
    last: u32,
}

/// The queries in the order of the trees by name, and the features of all candidates.
pub fn load(dump: &str, tasks: &[Value]) -> (Vec<Query>, Vec<[f64; N]>) {
    let mut trees: BTreeMap<String, Value> = BTreeMap::new();
    for entry in fs::read_dir(dump).unwrap() {
        let path = entry.unwrap().path();
        let mut value: Value = serde_json::from_slice(&fs::read(&path).unwrap()).unwrap();
        for text in value["texts"].as_object_mut().unwrap().values_mut() {
            *text = text["chunks"].take();
        }
        trees.insert(path.file_stem().unwrap().to_str().unwrap().to_owned(), value);
    }
    let (mut queries, mut features) = (Vec::new(), Vec::new());
    let (mut tasks, mut odd) = (tasks.iter(), 0);
    for (name, tree) in &trees {
        for query in tree["queries"].as_array().unwrap() {
            let task = tasks.next().expect("a task for every query");
            assert_eq!(task["repo"].as_str().unwrap(), name);
            let made = Query::new(query, &tree["texts"], task, features.len());
            for file in query["files"].as_array().unwrap() {
                features.push(std::array::from_fn(|i| file["f"][i].as_f64().unwrap()));
            }
            // The results of the binary.
            odd += usize::from(json!(made.places(&features, &WEIGHTS)) != query["hits"]);
            queries.push(made);
        }
    }
    assert!(tasks.next().is_none());
    eprintln!("{odd} of {} queries differ from the binary", queries.len());
    (queries, features)
}

fn lines(value: &Value) -> (u32, u32) {
    let number = |i: usize| u32::try_from(value[i].as_u64().unwrap()).unwrap();
    (number(0), number(1))
}

impl Query {
    fn new(query: &Value, texts: &Value, task: &Value, at: usize) -> Self {
        let list = |value: &Value| value.as_array().unwrap().clone();
        let files: Vec<File> = list(&query["files"])
            .iter()
            .map(|file| {
                let path = file["path"].as_str().unwrap().to_owned();
                File {
                    gain: (file["gain"][0].as_f64().unwrap(), file["gain"][1].as_f64().unwrap()),
                    order: list(&file["order"]).iter().map(|i| usize::try_from(i.as_u64().unwrap()).unwrap()).collect(),
                    chunks: list(&texts[&path]).iter().map(lines).collect(),
                    path,
                }
            })
            .collect();
        let is_semble = task["set"] == "semble";
        let (mut names, mut grades): (Vec<String>, Vec<f64>) = (Vec::new(), Vec::new());
        let wanted = list(&task["targets"]);
        let targets = wanted.iter().map(|target| {
            let path = target["path"].as_str().unwrap();
            let grade = target["grade"].as_f64().unwrap_or(1.0);
            let file = names.iter().position(|name| name == path).unwrap_or_else(|| {
                names.push(path.to_owned());
                grades.push(0.0);
                names.len() - 1
            });
            grades[file] = grades[file].max(grade);
            let ends = |long: &str, short: &str| long.strip_suffix(short).is_some_and(|rest| rest.ends_with('/'));
            let same = |hit: &str| hit == path || is_semble && (ends(hit, path) || ends(path, hit));
            let line = |key: &str| target[key].as_u64().map(|line| u32::try_from(line).unwrap());
            Target {
                is_file: files.iter().map(|file| same(&file.path)).collect(),
                lines: line("start_line").zip(line("end_line")),
                grade,
                file,
            }
        });
        let targets = targets.collect();
        Self { at, files, targets, grades, is_semble }
    }

    /// `Search::rank`.
    pub fn rank(&self, features: &[[f64; N]], weights: &[f64; N]) -> Vec<Hit> {
        let of = &features[self.at..self.at + self.files.len()];
        let values: Vec<f64> = of
            .iter()
            .zip(&self.files)
            .map(|(f, file)| f.iter().zip(weights).map(|(x, w)| x * w).sum::<f64>() + file.gain.0)
            .collect();
        let best_of = |file: usize| values[file] + self.files[file].gain.1;
        let mut order: Vec<usize> = (0..values.len()).collect();
        order.sort_by(|&a, &b| best_of(b).total_cmp(&best_of(a)));
        let mut ranked: Vec<(f64, usize, usize)> = Vec::new();
        for &file in order.iter().take(K) {
            let further = (1..).map(|i| values[file] - GAP * f64::from(i));
            let worth = std::iter::once(best_of(file)).chain(further);
            ranked.extend(self.files[file].order.iter().zip(worth).map(|(&chunk, value)| (value, file, chunk)));
        }
        ranked.sort_by(|a, b| b.0.total_cmp(&a.0));
        let mut shown: Vec<(usize, Range<usize>)> = Vec::new();
        for (_, file, chunk) in ranked {
            let is_shown = |at: usize| shown.iter().any(|(other, range)| *other == file && range.contains(&at));
            if shown.len() == K || is_shown(chunk) {
                continue;
            }
            let range = with_context(&self.files[file].chunks, chunk, CONTEXT / (shown.len() as u32 + 1), is_shown);
            shown.push((file, range));
        }
        let hit = |(file, range): (usize, Range<usize>)| {
            let chunks = &self.files[file].chunks;
            Hit { file, first: chunks[range.start].0, last: chunks[range.end - 1].1 }
        };
        shown.into_iter().map(hit).collect()
    }

    /// Path and lines of every result.
    pub fn places(&self, features: &[[f64; N]], weights: &[f64; N]) -> Vec<Value> {
        let hits = self.rank(features, weights).into_iter();
        hits.map(|hit| json!([self.files[hit.file].path, hit.first, hit.last])).collect()
    }

    /// NDCG@10 by file and by span, and the lines of the first five results.
    pub fn score(&self, features: &[[f64; N]], weights: &[f64; N]) -> [f64; 3] {
        let hits = self.rank(features, weights);
        let lines = hits.iter().take(5).map(|hit| f64::from(hit.last + 1 - hit.first)).sum();
        let discount = |place: usize| 1.0 / ((place + 2) as f64).log2();
        let covers = |target: &Target, hit: &Hit| {
            target.is_file[hit.file] && target.lines.is_none_or(|(a, b)| hit.last >= a && hit.first <= b)
        };
        let ideal = |mut grades: Vec<f64>| {
            grades.sort_by(|a, b| b.total_cmp(a));
            grades.iter().take(K).enumerate().map(|(i, grade)| grade * discount(i)).sum::<f64>()
        };
        let spans = self.targets.iter().map(|t| (hits.iter().position(|hit| covers(t, hit)), t.grade));
        if self.is_semble {
            let mut places: Vec<usize> = spans.filter_map(|(place, _)| place).collect();
            places.sort_unstable();
            places.dedup();
            let found: f64 = places.into_iter().map(discount).sum();
            let score = found / ideal(vec![1.0; self.targets.len()]);
            return [score, score, lines];
        }
        let span: f64 = spans.filter_map(|(place, grade)| Some(grade * discount(place?))).sum();
        let of_file = |file: usize| {
            let target = self.targets.iter().find(|target| target.file == file)?;
            hits.iter().position(|hit| target.is_file[hit.file])
        };
        let file: f64 = (0..self.grades.len()).filter_map(|f| Some(self.grades[f] * discount(of_file(f)?))).sum();
        let grades = self.targets.iter().map(|target| target.grade).collect();
        [(file / ideal(self.grades.clone())).min(1.0), (span / ideal(grades)).min(1.0), lines]
    }
}

fn with_context(chunks: &[(u32, u32)], chunk: usize, lines: u32, is_shown: impl Fn(usize) -> bool) -> Range<usize> {
    let mut range = chunk..chunk + 1;
    loop {
        let before = range.start.checked_sub(1).filter(|&at| !is_shown(at)).map(|at| at..range.end);
        let after = (range.end < chunks.len() && !is_shown(range.end)).then(|| range.start..range.end + 1);
        let size = |range: &Range<usize>| chunks[range.end - 1].1 + 1 - chunks[range.start].0;
        match before.into_iter().chain(after).min_by_key(size).filter(|range| size(range) <= lines) {
            Some(wider) => range = wider,
            None => return range,
        }
    }
}
