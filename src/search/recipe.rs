//! Every constant of the ranking, as data: experiments/017-consolidation chose them, and its README has the formulas.
//! A refit changes numbers here, and nothing else.

/// How a field counts: weight, how much its length matters, its usual number of words.
pub struct Field {
    pub weight: f64,
    pub length: f64,
    pub average: f64,
}

pub const NAME: Field = Field { weight: 6.0, length: 0.75, average: 3.0 };
pub const COMMENT: Field = Field { weight: 1.5, length: 0.5, average: 23.0 };
pub const CODE: Field = Field { weight: 1.0, length: 0.5, average: 54.0 };
pub const HEADER: Field = Field { weight: 1.0, length: 0.5, average: 8.0 };
/// Of a file, as the next one.
pub const STEM: Field = Field { weight: 2.0, length: 1.0, average: 1.6 };
pub const DIRECTORIES: Field = Field { weight: 1.0, length: 0.0, average: 1.0 };

/// How fast more of a term in a chunk stops to matter.
pub const K1: f64 = 0.45;
pub const PATH_WEIGHT: f64 = 0.4;
pub const PATH_K1: f64 = 8.0;
/// The share of a whole word that its exact form, and the joint of two neighbours in the query, add.
pub const WEAK: f64 = 0.0625;

/// The same for a term in a whole file, counted per 1000 words.
pub const DENSITY_K1: f64 = 2.0;
/// What a stem of a name adds to it when no definition has it.
pub const UNDEFINED: f64 = 0.1;

/// The files of this many best chunks are ranked.
pub const POOL: usize = 128;
/// This many best chunks are scored by their text.
pub const TEXT_POOL: usize = 64;
/// What every further chunk of a file loses.
pub const GAP: f64 = 3.0;

/// The score of a file is the sum of its features with these weights.
pub struct Weights {
    pub bm: f64,
    pub dens: f64,
    pub shimmer: f64,
    pub file_vec: f64,
    pub def_name: f64,
    pub lang: f64,
    pub is_test: f64,
}

pub const WEIGHTS: Weights =
    Weights { bm: 1.24, dens: 2.68, shimmer: 3.43, file_vec: 2.54, def_name: 2.65, lang: 2.12, is_test: -3.88 };
