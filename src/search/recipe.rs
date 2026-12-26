//! Every constant of the ranking, as data: experiments/017-consolidation, 020-semble-gap, 024-one-recipe,
//! 031-accuracy-ties and 043-tune-gravitino-velox chose them, and their READMEs have the formulas.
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

/// What a word of the names that the caller guesses counts, next to a word of the query: experiments/051-agent-names.
pub const GUESSED: f32 = 0.5;
/// A guessed word that more chunks have than this number and this share of all, as `get` or `size`, does not count: it says
/// little, and its lists are the longest.
pub const COMMON: (f64, f64) = (100.0, 0.08);

/// The files of this many best chunks are ranked.
pub const POOL: usize = 128;
/// And the files of this many best chunks of different files.
pub const FILE_POOL: usize = 64;
/// This many best chunks are scored by their text.
pub const TEXT_POOL: usize = 64;
/// And this many best chunks of every documentation file among these, unless the query is a symbol.
pub const SECTIONS: usize = 2;
/// What every further chunk of a file loses.
pub const GAP: f64 = 3.0;
/// When the whole query is a symbol: what the chunk that defines it gains, and what its file gains if it has that name too.
pub const DEFINES: f64 = 3.0;
pub const NAMED: f64 = 1.0;
/// The first result grows by its neighbours up to this many lines, the second up to half of it, the third up to a third.
pub const CONTEXT: u32 = 40;

/// Every file has a value for each of these, and `WEIGHTS` a weight. The score of a file is the sum of the products.
#[derive(Clone, Copy, Debug)]
pub struct Features {
    pub bm: f64,
    pub dens: f64,
    pub shimmer: f64,
    /// For a name that a candidate defines, how much of it the file has.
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
    /// Whether a string literal has the query word for word, as it has an error message.
    pub quoted: f64,
}

/// The seven of experiments/017-consolidation, the six of experiments/024-one-recipe, then the one of
/// experiments/043-tune-gravitino-velox.
pub const WEIGHTS: Features = Features {
    bm: 1.24,
    dens: 2.68,
    shimmer: 3.43,
    file_vec: 2.54,
    def_name: 2.65,
    lang: 2.12,
    is_test: -3.88,
    ex_func: 1.86,
    extra_frac: -0.91,
    depth_frac: -1.89,
    n_lines: 4.08,
    path_vec: 1.59,
    doc75: -4.16,
    quoted: 3.0,
};

/// How much the query says, as the sum of the rarity of its stems: up to the first the gate is open, from the second it is
/// shut.
pub const GATE: (f64, f64) = (15.0, 30.0);
/// The gate is shut too when one text has this share of the query word for word: then the query says where to look.
pub const SAID: f64 = 0.7;
/// A string literal counts if it has more than this share of the query.
pub const QUOTED: f64 = 0.3;
