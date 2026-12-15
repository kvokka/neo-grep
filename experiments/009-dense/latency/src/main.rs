//! Query-time cost of the dense branch on this CPU: brute-force int8, binary + int8 rescoring, static MaxSim.
//! Input: raw arrays from dump.py. Usage: latency RAW_DIR. Safe, auto-vectorised code only.
use rayon::prelude::*;
use std::{fs, hint::black_box, path::Path, time::Instant};

const D: usize = 256;

fn dot(a: &[i8], b: &[i8]) -> i32 {
    a.iter().zip(b).map(|(x, y)| *x as i32 * *y as i32).sum()
}

fn i8s(p: &Path, f: &str) -> Vec<i8> {
    fs::read(p.join(f)).unwrap().into_iter().map(|b| b as i8).collect()
}
fn u16s(p: &Path, f: &str) -> Vec<u16> {
    fs::read(p.join(f)).unwrap().chunks_exact(2).map(|b| u16::from_le_bytes([b[0], b[1]])).collect()
}
fn u32s(p: &Path, f: &str) -> Vec<u32> {
    fs::read(p.join(f)).unwrap().chunks_exact(4).map(|b| u32::from_le_bytes(b.try_into().unwrap())).collect()
}
fn u64s(p: &Path, f: &str) -> Vec<[u64; 4]> {
    let raw = fs::read(p.join(f)).unwrap();
    let word = |c: &[u8], i: usize| u64::from_le_bytes(c[i * 8..i * 8 + 8].try_into().unwrap());
    raw.chunks_exact(32).map(|c| [word(c, 0), word(c, 1), word(c, 2), word(c, 3)]).collect()
}

/// Indices of the k best (highest) scores, best first.
fn top(scores: Vec<(i32, u32)>, k: usize) -> Vec<u32> {
    let (mut s, k) = (scores, k);
    if s.len() > k {
        s.select_nth_unstable_by(k - 1, |a, b| b.cmp(a));
        s.truncate(k);
    }
    s.sort_unstable_by(|a, b| b.cmp(a));
    s.into_iter().map(|x| x.1).collect()
}

fn scan<T: Sync>(rows: &[T], width: usize, par: bool, k: usize, f: impl Fn(&[T]) -> i32 + Sync) -> Vec<u32> {
    let block = 16_384 * width;
    let one = |(b, part): (usize, &[T])| {
        let s = part.chunks_exact(width).enumerate().map(|(i, r)| (f(r), (b * 16_384 + i) as u32)).collect();
        top(s, k).into_iter().map(|i| (f(&rows[i as usize * width..][..width]), i)).collect::<Vec<_>>()
    };
    let all: Vec<_> = if par {
        rows.par_chunks(block).enumerate().flat_map_iter(one).collect()
    } else {
        rows.chunks(block).enumerate().flat_map(one).collect()
    };
    top(all, k)
}

/// Median and p95 of the time of f(i), in microseconds, over n queries (after one warm-up pass over 20).
fn time<R>(label: &str, n: usize, mut f: impl FnMut(usize) -> R) {
    (0..20.min(n)).for_each(|i| drop(black_box(f(i))));
    let mut us: Vec<f64> = (0..n)
        .map(|i| {
            let t = Instant::now();
            black_box(f(i));
            t.elapsed().as_secs_f64() * 1e6
        })
        .collect();
    us.sort_by(f64::total_cmp);
    println!("{label:<48} p50 {:>9.1} us   p95 {:>9.1} us", us[n / 2], us[n * 95 / 100]);
}

struct MaxSim {
    table: Vec<i8>,
    inv_norm: Vec<f32>,
    ids: Vec<u16>,
    off: Vec<u32>,
}

impl MaxSim {
    /// Score of each candidate chunk: sum over query tokens of weight * max cosine with the chunk's tokens.
    /// Each distinct document token is scored once per query (`slot` memo).
    fn rank(&self, q: &[u16], w: &[f32], cands: &[u32], slot: &mut [u32]) -> Vec<f32> {
        let n = q.len();
        let mut sims: Vec<f32> = Vec::with_capacity(4096 * n);
        let mut seen = Vec::with_capacity(4096);
        let mut best = vec![0f32; n];
        let row = |t: u16| &self.table[t as usize * D..][..D];
        let out = cands
            .iter()
            .map(|&c| {
                best.fill(0.0);
                for &t in &self.ids[self.off[c as usize] as usize..self.off[c as usize + 1] as usize] {
                    let s = &mut slot[t as usize];
                    if *s == 0 {
                        seen.push(t);
                        *s = seen.len() as u32;
                        let inv = self.inv_norm[t as usize];
                        sims.extend(q.iter().map(|&u| dot(row(u), row(t)) as f32 * inv * self.inv_norm[u as usize]));
                    }
                    let at = (*s as usize - 1) * n;
                    for (b, x) in best.iter_mut().zip(&sims[at..at + n]) {
                        *b = b.max(*x);
                    }
                }
                best.iter().zip(w).map(|(b, w)| b * w).sum()
            })
            .collect();
        seen.iter().for_each(|&t| slot[t as usize] = 0);
        out
    }
}

fn main() {
    let dir = std::env::args().nth(1).expect("usage: latency RAW_DIR");
    let p = Path::new(&dir);
    let (vecs, queries) = (i8s(p, "vec.i8"), i8s(p, "query.i8"));
    let (bits, qbits) = (u64s(p, "bits.u8"), u64s(p, "qbits.u8"));
    let q = |i: usize| &queries[i * D..][..D];
    let total = vecs.len() / D;
    for n in [26_017, total] {
        let (v, b) = (&vecs[..n * D], &bits[..n]);
        for par in [false, true] {
            let th = if par { rayon::current_num_threads() } else { 1 };
            time(&format!("int8 scan top-50, {n} chunks, {th} threads"), 200, |i| scan(v, D, par, 50, |r| dot(r, q(i))));
            time(&format!("binary scan top-512 + int8, {n} chunks, {th} threads"), 200, |i| {
                let qb = qbits[i];
                let ham = |r: &[[u64; 4]]| -((0..4).map(|w| (r[0][w] ^ qb[w]).count_ones()).sum::<u32>() as i32);
                let c = scan(b, 1, par, 512, ham);
                top(c.into_iter().map(|c| (dot(&v[c as usize * D..][..D], q(i)), c)).collect(), 50)
            });
        }
    }
    let norm = fs::read(p.join("table_inv_norm.f32")).unwrap();
    let ms = MaxSim {
        table: i8s(p, "table.i8"),
        inv_norm: norm.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect(),
        ids: u16s(p, "ids.u16"),
        off: u32s(p, "off.u32"),
    };
    let (qi, qo) = (u16s(p, "q_ids.u16"), u32s(p, "q_off.u32"));
    let nq = qo.len() - 1;
    let docs = (ms.off.len() - 1) as u32;
    let mut slot = vec![0u32; ms.inv_norm.len()];
    for k in [32, 64, 128, 200] {
        // spread candidates over the corpus: worst case for cache and token reuse
        time(&format!("static MaxSim, K={k}, 1 thread"), 200, |i| {
            let q = &qi[qo[i % nq] as usize..qo[i % nq + 1] as usize];
            let c: Vec<u32> = (0..k).map(|j| (i as u32 * 7919 + j * 104_729) % docs).collect();
            ms.rank(q, &[1.0; 64][..q.len()], &c, &mut slot)
        });
    }
}
