use std::collections::{HashMap, HashSet};
use std::io;

use num_traits::AsPrimitive;

use super::query::{can_begin_part, first_letters, had, letters, rarity, said, strings};
use super::{Candidates, Looked, Part, Place, Search, within};
use crate::scope::{par_map, trace};
use crate::search::encode::{Encoded, file_name_stems, file_name_term, path_names};
use crate::search::index::text;
use crate::search::recipe::{
    DENSITY_K1, FILE_K1, FILE_LENGTH, FILE_POOL, Features, K1, LINES_SCALE, PATH_K1, PATH_WEIGHT, POOL, QUOTED, SAID,
    SECTIONS, TEXT_POOL, UNDEFINED,
};
use crate::search::segment::{Outline, unpack};
use crate::search::stem::start;
use crate::search::words::{parts, stems, words};
use crate::search::{lang, vector};

struct Selection {
    pool: Vec<(Place, f32)>,
    files: Vec<usize>,
    scores: Vec<Vec<f32>>,
}

impl Search<'_> {
    pub fn candidates(&self) -> io::Result<Candidates> {
        let corrections = self.corrections()?;
        let terms = self.terms(&corrections)?;
        trace("find the terms");
        let (scores, in_paths) = self.bm25f(&terms)?;
        let Selection { pool, files, scores } = self.select(&scores, &in_paths);
        let content = self.query.content_stems(&corrections);
        let mut gate = self.gate(&content)?;
        let parts = self.parts()?;
        // Only an open gate can be shut by the texts, and a symbol is no message.
        let uses = (gate > 0.0, self.query.symbol.is_none());
        let mut wanted = self.query.wanted();
        let density = self.density(&terms, &files, &in_paths)?;
        trace("add up the files");
        let Looked { outlines, names, shimmer, quoted, said } =
            self.look_into(&files, &self.texts(&files, &pool, &scores), &content, &parts, uses)?;
        trace("look into the files");
        let definers = |wanted: &[&str]| outlines.iter().filter(|outline| outline.defines(wanted)).count();
        let is_symbol = self.query.symbol.is_some();
        if is_symbol && definers(&wanted) == 0 {
            // Nobody has it like this, so it can have a typo or be written in another style: `getUser` for `get_user`.
            wanted.extend(names.iter().filter(|(share, _)| *share > 1.0 - 1e-9).map(|(_, name)| name.as_str()));
        }
        let whole = [self.query.text.as_str()];
        let definers = definers(if is_symbol { &wanted } else { &whole });
        if said >= SAID || (is_symbol && definers == 1) {
            gate = 0.0;
        }
        let paths: Vec<&str> = files.iter().map(|&file| self.index.files[file].path.as_str()).collect();
        let direction = vector::direction(&self.query.meaning);
        let of_files = if definers > 0 {
            // A defined name says more by its count than by its meaning: the file that is about it has it most.
            let sums: Vec<f64> = scores.iter().map(|chunks| chunks.iter().copied().map(f64::from).sum()).collect();
            let most = sums.iter().copied().fold(f64::MIN, f64::max);
            sums.into_iter().map(|sum| (sum / most).sqrt()).collect()
        } else {
            scaled(outlines.iter().map(|outline| vector::cosine(&direction, &outline.vector)).collect())
        };
        let mut of_paths = vec![0.0; files.len()];
        let mut unexplained = of_paths.clone();
        if gate > 0.0 {
            let cosine = |path: &&str| vector::product(&direction, &vector::direction(&path_words(path)));
            of_paths = scaled(paths.iter().map(cosine).collect());
            trace("compare the paths");
            unexplained = self.unexplained(&content, &paths)?;
            trace("explain the file names");
        }
        let words: HashSet<String> = self.query.words.iter().map(|(word, _)| word.to_lowercase()).collect();
        let asks_for_tests = words.iter().any(|word| is_word_for_tests(word));
        let flag = |is_set| f64::from(u8::from(is_set));
        // Per extension, of which there are few: the names of the languages are in one long list.
        let mut asked: HashMap<String, bool> = HashMap::new();
        let mut asks_for_language = |extension: String| {
            let is_asked = |extension: &String| words.contains(extension) || words.contains(lang::name(extension));
            *asked.entry(extension).or_insert_with_key(is_asked)
        };
        let features = paths.iter().enumerate().map(|(i, path)| {
            let (dens, doc75) = density[i];
            Features {
                bm: f64::from(scores[i].iter().copied().fold(f32::MIN, f32::max)) / 10.0,
                dens,
                shimmer: shimmer[i],
                file_vec: of_files[i],
                def_name: names[i].0,
                lang: flag(asks_for_language(lang::extension(path))),
                is_test: flag(!asks_for_tests && is_test(path)),
                ex_func: flag(outlines[i].definitions().any(|(name, _, is_fn)| is_fn && wanted.contains(&name))),
                extra_frac: gate * unexplained[i],
                depth_frac: gate * depth(path) / (self.totals.depth / self.totals.files + 1.0),
                n_lines: gate * f64::from(outlines[i].lines).ln_1p() / LINES_SCALE,
                path_vec: gate * of_paths[i],
                doc75: gate * doc75,
                quoted: (quoted[i] - QUOTED).max(0.0) / (1.0 - QUOTED),
            }
        });
        let features = features.collect();
        let wanted = wanted.into_iter().map(str::to_owned).collect();
        Ok(Candidates {
            #[cfg(test)]
            terms,
            #[cfg(test)]
            pool,
            #[cfg(test)]
            gate,
            files,
            outlines,
            wanted,
            scores,
            features,
        })
    }

    /// Keep the strongest chunks and the scores of all chunks in their files.
    fn select(&self, scores: &[Vec<f32>], in_paths: &[f32]) -> Selection {
        let text_scores = |file: usize| {
            let file = &self.index.files[file];
            let Encoded { first, count, .. } = file.encoded;
            &scores[file.segment][first as usize..(first + count) as usize]
        };
        let scores_of = |file: usize| text_scores(file).iter().map(move |score| score + in_paths[file]);
        // The best chunk of every file. Without these one long file could take all places in the pool.
        let top = |file: usize| {
            // No score is negative, so their bits have the same order, and integers are compared many at a time.
            f32::from_bits(text_scores(file).iter().map(|score| score.to_bits()).fold(0, u32::max)) + in_paths[file]
        };
        let all_tops: Vec<f32> = (0..self.index.files.len()).map(top).collect();
        let found = all_tops.iter().enumerate().filter(|(_, score)| **score > 0.0);
        let mut tops = best(found.map(|(file, score)| ((file, 0), *score)), POOL);
        // That many chunks are at least this good, so only a few files have chunks for the pool.
        let floor = tops.get(POOL - 1).map_or(0.0, |(_, score)| *score);
        tops.truncate(FILE_POOL);
        let chunks = |file: usize| scores_of(file).enumerate().map(move |(chunk, score)| ((file, chunk), score));
        let near = (0..all_tops.len()).filter(|&file| all_tops[file] >= floor);
        let pool = best(near.flat_map(chunks).filter(|(_, score)| *score > 0.0), POOL);
        trace("score the chunks");

        let mut files: Vec<usize> = pool.iter().chain(&tops).map(|((file, _), _)| *file).collect();
        files.sort_unstable();
        files.dedup();
        let kept = files.iter().map(|&file| scores_of(file).collect()).collect();
        Selection { pool, files, scores: kept }
    }

    /// Per file, the chunks to score by their text, and how many of them are among the best of all. The others are there
    /// because documentation says in prose what code repeats in names, so code takes its places among the best.
    fn texts(&self, files: &[usize], pool: &[(Place, f32)], scores: &[Vec<f32>]) -> Vec<(Vec<usize>, usize)> {
        let mut texts = vec![(Vec::new(), 0); files.len()];
        for &((file, chunk), _) in pool.iter().take(TEXT_POOL) {
            let (chunks, count) = &mut texts[files.partition_point(|&other| other < file)];
            chunks.push(chunk);
            *count += 1;
        }
        let is_document = |file: usize| self.query.symbol.is_none() && lang::is_document(&self.index.files[file].path);
        for (at, (chunks, _)) in texts.iter_mut().enumerate().filter(|(at, _)| is_document(files[*at])) {
            let sections = scores[at].iter().enumerate().map(|(chunk, score)| ((0, chunk), *score));
            for ((_, chunk), _) in best(sections.filter(|(_, score)| *score > 0.0), SECTIONS) {
                if !chunks.contains(&chunk) {
                    chunks.push(chunk);
                }
            }
        }
        texts
    }

    /// All of it at once for a file: for a part of it, the threads would take as long to start as they save. `uses`:
    /// whether `said` and `quoted` are wanted.
    fn look_into(
        &self,
        files: &[usize],
        texts: &[(Vec<usize>, usize)],
        content: &[String],
        parts: &[Part],
        uses: (bool, bool),
    ) -> io::Result<Looked> {
        let near: Vec<(usize, &(Vec<usize>, usize))> = files.iter().copied().zip(texts).collect();
        let look = |(): &mut (), (file, texts): &(usize, &(Vec<usize>, usize))| {
            Some(self.index.outline(*file).and_then(|outline| {
                let name = self.best_name(content, &outline)?;
                let scores = self.shimmer(*file, texts, &outline, parts, uses)?;
                Ok((outline, name, scores))
            }))
        };
        // A text takes about as long as 4 KB of outline.
        let weight = |(file, (near, _)): &(usize, &(Vec<usize>, usize))| {
            near.len() as u64 * 4096 + u64::from(self.index.files[*file].encoded.outline.len)
        };
        let threads = std::thread::available_parallelism().map_or(1, std::num::NonZero::get);
        let mut looked = Looked::default();
        for found in par_map(threads, &near, weight, || (), look) {
            let (outline, name, (score, said, quoted)) = found?;
            looked.outlines.push(outline);
            looked.names.push(name);
            looked.shimmer.push(score);
            looked.quoted.push(quoted);
            looked.said = looked.said.max(said);
        }
        let best = looked.shimmer.iter().copied().fold(0.0, f64::max);
        if best > 0.0 {
            for score in &mut looked.shimmer {
                *score /= best;
            }
        }
        Ok(looked)
    }

    /// The scores of the chunks of every segment by their text, and of every file by its path.
    fn bm25f(&self, terms: &[(String, f64)]) -> io::Result<(Vec<Vec<f32>>, Vec<f32>)> {
        let mut scores: Vec<Vec<f32>> =
            self.index.segments.iter().map(|segment| vec![0.0; segment.len as usize]).collect();
        let mut in_paths = vec![0.0; self.index.files.len()];
        // As in the reference, the sums are kept in 32 bits and added to in 64.
        let add = |sum: &mut f32, more: f64| *sum = (f64::from(*sum) + more).as_();
        for (term, rarity) in terms {
            let gains: Vec<f64> =
                (0..=255).map(|weight| rarity * (K1 + 1.0) * unpack(weight) / (unpack(weight) + K1)).collect();
            for ((live, lists), scores) in self.lists(term)?.into_iter().zip(&mut scores) {
                for (&chunk, &weight) in lists.chunks.iter().zip(&lists.weights) {
                    add(&mut scores[chunk as usize], gains[usize::from(weight)]);
                }
                for &(file, weight) in &lists.paths {
                    if let Some((_, _, file)) = live.file(file) {
                        let weight = f64::from(weight);
                        add(&mut in_paths[*file], rarity * PATH_WEIGHT * (PATH_K1 + 1.0) * weight / (weight + PATH_K1));
                    }
                }
            }
        }
        Ok((scores, in_paths))
    }

    /// The best score of the `near` chunks of a file by their text. And the largest share of the query's `parts` that one
    /// of the first `count` says, and that one has in its string literals, as far as `uses` wants them.
    fn shimmer(
        &self,
        file: usize,
        (near, count): &(Vec<usize>, usize),
        outline: &Outline,
        parts: &[Part],
        uses: (bool, bool),
    ) -> io::Result<(f64, f64, f64)> {
        let file = &self.index.files[file];
        let (stem, dirs) = path_names(&file.path);
        let (mut best, mut most_said, mut most_quoted) = (0.0, 0.0, 0.0);
        for (i, chunk) in near.iter().enumerate().filter_map(|(i, chunk)| Some((i, outline.chunks.get(*chunk)?))) {
            let text = text(&self.index.root, file, chunk)?;
            let has = if i < *count { had(parts, &text) } else { 0.0 };
            if uses.0 && has >= SAID {
                most_said = f64::max(most_said, said(parts, &text));
            }
            if uses.1 && has > QUOTED {
                let strings = strings(&text);
                if had(parts, &strings) > QUOTED {
                    most_quoted = f64::max(most_quoted, said(parts, &strings));
                }
            }
            let text = format!("{}\n{text}", outline.header(chunk));
            let score = self.query.shimmer.score(&format!("{} {stem} {stem} {stem} {dirs}", text.trim()));
            best = f64::max(best, score.into());
        }
        Ok((best, most_said, most_quoted))
    }

    /// Per file, how much of the query it has as a whole, for its length: by how dense the terms are, and as BM25 does
    /// it for a document.
    fn density(&self, terms: &[(String, f64)], files: &[usize], in_paths: &[f32]) -> io::Result<Vec<(f64, f64)>> {
        let mean = self.totals.words.max(1.0) / self.totals.files;
        let mut sums: Vec<(f64, f64)> = files.iter().map(|&file| (f64::from(in_paths[file]), 0.0)).collect();
        for (term, rarity) in terms {
            let lists = self.lists(term)?;
            for ((density, document), &file) in sums.iter_mut().zip(files) {
                let file = &self.index.files[file];
                let lists = &lists[file.segment].1;
                let range = file.encoded.first..file.encoded.first + file.encoded.count;
                let sum: f64 = lists.weights[within(&lists.chunks, range)].iter().map(|weight| unpack(*weight)).sum();
                let per_thousand = sum * 1000.0 / f64::from(file.encoded.words.max(1));
                *density += rarity * per_thousand / (per_thousand + DENSITY_K1);
                let length = 1.0 - FILE_LENGTH + FILE_LENGTH * f64::from(file.encoded.words) / mean;
                *document += rarity * sum / length / (sum / length + FILE_K1);
            }
        }
        let ideal = (K1 + 1.0) * terms.iter().map(|(_, rarity)| rarity).sum::<f64>();
        let ideal = if ideal > 0.0 { ideal } else { 1.0 };
        Ok(sums.into_iter().map(|(density, document)| (density / ideal, document / ideal)).collect())
    }

    /// How much of the query the best name of a definition in a file has, and how much of the name the query has. With the
    /// name.
    fn best_name(&self, content: &[String], outline: &Outline) -> io::Result<(f64, String)> {
        let rarity_of = |stem: &str| {
            Ok::<f64, io::Error>(match self.definers(stem)? {
                0 if self.is_known(stem)? => (2.0 * self.totals.files + 2.0).ln(),
                definers => rarity(self.totals.files, definers.as_()),
            })
        };
        let mut asked: Vec<(&str, f64)> = Vec::new();
        for stem in content {
            asked.push((stem, rarity_of(stem)?));
        }
        let total: f64 = asked.iter().map(|(_, rarity)| rarity).sum();
        // A name that shares a stem has a part that begins with the start of it.
        let starts = asked.iter().map(|(stem, rarity)| (start(stem), rarity));
        let starts: Vec<(u32, u32, &str, f64)> =
            starts.map(|(start, rarity)| (letters(start), first_letters(start), start, *rarity)).collect();
        // The most that a name can share. Its stems take much longer.
        let limit = |name: &str| -> f64 {
            // Outside ASCII a letter can turn into another one in a stem, as the Kelvin sign into `k`.
            if !name.is_ascii() {
                return total;
            }
            let (all, first) = (letters(name), first_letters(name));
            let can_have = |&&(letters, firsts, start, _): &&(u32, u32, &str, f64)| {
                // The letters rule out most names, and are faster to compare.
                all & letters == letters && (first & firsts != 0 || start.is_empty()) && can_begin_part(name, start)
            };
            starts.iter().filter(can_have).map(|(.., rarity)| rarity).sum()
        };
        let names = outline.definitions().map(|(name, ..)| (limit(name), name));
        let mut names: Vec<(f64, &str)> = names.filter(|(limit, _)| *limit > 0.0).collect();
        // Of two names that are as good, the one that is defined first stays the best: the sort keeps their order.
        names.sort_by(|a, b| b.0.total_cmp(&a.0));
        let mut best = (0.0, "");
        for (limit, name) in names {
            // A name has at least what it shares, so most of them cannot be better.
            if limit / total <= best.0 {
                break;
            }
            let mut stems = stems(name);
            stems.sort_unstable();
            stems.dedup();
            let shared = asked.iter().filter(|(stem, _)| stems.iter().any(|other| other == stem));
            let shared: f64 = shared.map(|(_, rarity)| rarity).sum();
            if shared / total <= best.0 {
                continue;
            }
            let mut own = 0.0;
            for stem in &stems {
                let rarity = rarity_of(stem)?;
                own += if rarity > 0.0 { rarity } else { UNDEFINED };
            }
            let share = shared / total * shared / own;
            if share > best.0 {
                best = (share, name);
            }
        }
        Ok((best.0, best.1.to_owned()))
    }

    /// Per file: which share of its name the query does not explain, a rare stem counting more. `web socket` explains
    /// `websocket`.
    fn unexplained(&self, content: &[String], paths: &[&str]) -> io::Result<Vec<f64>> {
        let said: Vec<&str> = self.query.words.iter().flat_map(|(_, stems)| stems).map(String::as_str).collect();
        let joined = (2..=3).flat_map(|count| said.windows(count).map(<[&str]>::concat));
        let explained: HashSet<String> = joined.chain(content.iter().cloned()).collect();
        let mut rarities: HashMap<String, f64> = HashMap::new();
        let mut shares = Vec::new();
        for path in paths {
            let mut stems = file_name_stems(path);
            let is_explained = explained.contains(&stems.concat());
            stems.sort_unstable();
            stems.dedup();
            let (mut all, mut extra) = (0.0, 0.0);
            for stem in stems {
                let rarity = if let Some(rarity) = rarities.get(&stem) {
                    *rarity
                } else {
                    rarity(self.totals.files, self.definers(&file_name_term(&stem))?.as_())
                };
                all += rarity;
                extra += if is_explained || explained.contains(&stem) { 0.0 } else { rarity };
                rarities.insert(stem, rarity);
            }
            shares.push(if all > 0.0 { extra / all } else { 0.0 });
        }
        Ok(shares)
    }

    /// Name and line of the definitions in a file that the query asks for, the best first.
    pub(super) fn asked<'b>(&self, wanted: &[&str], outline: &'b Outline) -> Vec<(&'b str, u32)> {
        let definitions = outline.definitions().filter(|(name, ..)| wanted.contains(name));
        let mut asked: Vec<(&str, u32)> = definitions.map(|(name, line, _)| (name, line)).collect();
        let defines = |member: &&String| outline.definitions().any(|(name, ..)| name == member.as_str());
        if let Some(member) = self.query.members.iter().find(defines) {
            // Not the type itself, and what comes after its start before what comes before.
            let start = asked.iter().find(|(name, _)| name != member).map_or(0, |(_, line)| *line);
            let members = outline.definitions().filter(|(name, ..)| name == member);
            asked = members.map(|(name, line, _)| (name, line)).collect();
            asked.sort_by_key(|(_, line)| *line < start);
        }
        asked
    }
}
/// Moves the lowest to 0 and the highest to 1.
fn scaled(values: Vec<f64>) -> Vec<f64> {
    let (low, high) = values.iter().fold((f64::MAX, f64::MIN), |(low, high), x| (low.min(*x), high.max(*x)));
    values.into_iter().map(|x| (x - low) / (high - low).max(1e-6)).collect()
}

/// The number of directories in a path.
pub(super) fn depth(path: &str) -> f64 {
    path.bytes().map(|byte| u32::from(byte == b'/')).sum::<u32>().into()
}

/// The last directory and the name of a file, in single words.
pub(super) fn path_words(path: &str) -> String {
    let directory = path.rsplit('/').nth(1).unwrap_or_default();
    let found = words(directory).chain(words(path_names(path).0));
    found.flat_map(|(_, word)| parts(word)).collect::<Vec<_>>().join(" ")
}

/// Whether a query with this word in lower case asks for tests.
fn is_word_for_tests(word: &str) -> bool {
    matches!(word.strip_suffix('s').unwrap_or(word), "test" | "testing" | "spec" | "fixture" | "mock")
}

/// Whether the path is that of a test.
pub(super) fn is_test(path: &str) -> bool {
    let lower = path.to_lowercase();
    let is_word = |part: &str| matches!(part, "test" | "tests" | "testing" | "spec" | "specs");
    let (stem, extension) = path.rsplit_once('.').unwrap_or((path, ""));
    let before = ["Test", "Tests", "Spec", "Specs", "TestCase"].iter().find_map(|end| stem.strip_suffix(end));
    let is_class = before.is_some_and(|name| name.ends_with(|c: char| c.is_ascii_lowercase() || c.is_ascii_digit()))
        && !extension.is_empty()
        && extension.chars().all(|c| c.is_alphanumeric() || c == '_');
    lower.split(['/', '_', '.', '-']).any(is_word) || is_class
}

/// The `count` best of `scored`, which comes in the order that decides ties, best first.
fn best(scored: impl Iterator<Item = (Place, f32)>, count: usize) -> Vec<(Place, f32)> {
    let order = |a: &(Place, f32), b: &(Place, f32)| b.1.total_cmp(&a.1).then(a.0.cmp(&b.0));
    let mut kept: Vec<(Place, f32)> = Vec::new();
    let mut floor = f32::NEG_INFINITY;
    scored.for_each(|hit| {
        if hit.1 > floor {
            kept.push(hit);
            // Cutting now and then keeps the list short and raises the floor, which stops almost everything.
            if kept.len() == 8 * count {
                kept.select_nth_unstable_by(count - 1, order);
                kept.truncate(count);
                floor = kept[count - 1].1;
            }
        }
    });
    kept.sort_unstable_by(order);
    kept.truncate(count);
    kept
}
