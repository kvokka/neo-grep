//! Every constant of the ranking, as data: experiments/017-consolidation and
//! experiments/020-semble-gap chose them, and their READMEs have the formulas.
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
/// The same for a term in a whole file, with this weight of its length.
pub const FILE_K1: f64 = 4.0;
pub const FILE_LENGTH: f64 = 0.75;
/// Brings the logarithm of the number of lines down to the size of the other features.
pub const LINES_SCALE: f64 = 8.0;
/// What a stem of a name adds to it when no definition has it.
pub const UNDEFINED: f64 = 0.1;

/// The files of this many best chunks are ranked.
pub const POOL: usize = 128;
/// This many best chunks are scored by their text.
pub const TEXT_POOL: usize = 64;
/// What every further chunk of a file loses.
pub const GAP: f64 = 3.0;

/// Every file has a value for each of these, and the recipe a weight. The score of a file is the sum of the products.
#[derive(Clone, Copy, Debug)]
pub struct Features {
    pub bm: f64,
    pub dens: f64,
    pub shimmer: f64,
    pub file_vec: f64,
    pub def_name: f64,
    pub lang: f64,
    pub is_test: f64,
    pub ex_func: f64,
    /// These and what follows tell which file is the main one, so they are multiplied by the gate.
    pub extra_frac: f64,
    pub depth_frac: f64,
    pub n_lines: f64,
    pub path_vec: f64,
    pub doc75: f64,
}

pub struct Recipe {
    /// The files of this many best chunks of different files are ranked too.
    pub files: usize,
    /// How much the query says, as the sum of the rarity of its stems: up to the first the gate is open, from the second
    /// it is shut.
    pub gate: (f64, f64),
    pub weights: Features,
}

/// experiments/017-consolidation. Its gate is always shut.
const R017: Recipe = Recipe {
    files: 0,
    gate: (-2.0, -1.0),
    weights: Features {
        bm: 1.24,
        dens: 2.68,
        shimmer: 3.43,
        file_vec: 2.54,
        def_name: 2.65,
        lang: 2.12,
        is_test: -3.88,
        ex_func: 0.0,
        extra_frac: 0.0,
        depth_frac: 0.0,
        n_lines: 0.0,
        path_vec: 0.0,
        doc75: 0.0,
    },
};

/// experiments/020-semble-gap.
const R020: Recipe = Recipe {
    files: 64,
    gate: (15.0, 30.0),
    weights: Features {
        bm: 1.28,
        dens: 3.57,
        shimmer: 2.87,
        file_vec: 2.99,
        def_name: 2.03,
        lang: 2.44,
        is_test: -5.25,
        ex_func: 2.02,
        extra_frac: -0.73,
        depth_frac: -1.83,
        n_lines: 4.16,
        path_vec: 1.37,
        doc75: -3.96,
    },
};

impl Recipe {
    pub fn named(name: &str) -> &'static Self {
        if name == "020" { &R020 } else { &R017 }
    }

    /// 017, unless `NG_RECIPE=020`. 017 is better on large repositories and on questions about places in the code, 020 on
    /// semble's benchmark, where the central file of a small project is the answer (experiments/022-recipe-020-port).
    pub fn chosen() -> &'static Self {
        Self::named(&std::env::var("NG_RECIPE").unwrap_or_default())
    }
}
