//! Converts the models in `models/` (`mise run fetch-models`) into flat tables that `ng` uses in place from its own
//! binary, so that a run parses no JSON and copies no matrix.

#[path = "src/search/vocab.rs"]
mod vocab;

use std::fs;
use std::path::Path;

use serde_json::Value;

fn main() {
    println!("cargo::rerun-if-changed=.cargo/rustc.sh");
    println!("cargo::rerun-if-env-changed=CFLAGS");
    let flags = std::env::var("CFLAGS").unwrap_or_default();
    for (flag, harm) in [("-fno-strict-aliasing", "corrupt memory"), ("-D__clang__", "are slow")] {
        assert!(flags.contains(flag), "CFLAGS must contain {flag}, or the grammars {harm} (see .cargo/config.toml)");
    }
    // 28,000 relocations of the grammars are read at every start: 677 KB, or 7 KB in this form. That needs glibc 2.36, in
    // the binary or, when it is not static (`.cargo/rustc.sh`), at run time. Ubuntu 22.04 and RHEL 9 are older.
    // shortcut: asks the machine that builds, upgrade when someone builds for another machine.
    let glibc = std::process::Command::new("getconf").arg("GNU_LIBC_VERSION").output();
    let glibc = glibc.ok().and_then(|out| String::from_utf8(out.stdout).ok());
    let minor = glibc.as_deref().and_then(|version| version.trim().strip_prefix("glibc 2.")?.parse::<u32>().ok());
    if std::env::var("CARGO_CFG_TARGET_OS").unwrap() == "linux" && minor.is_some_and(|minor| minor >= 36) {
        println!("cargo::rustc-link-arg-bins=-Wl,-z,pack-relative-relocs");
    }
    let out = std::env::var("OUT_DIR").unwrap();
    let write = |name: &str, bytes: &[u8]| fs::write(Path::new(&out).join(name), bytes).unwrap();

    let dense = read("models/blink-code-16M-int8/model.safetensors");
    write("dense.vocab", &vocab_table("models/blink-code-16M-int8/tokenizer.json", 62_500));
    write("dense.rows", tensor(&dense, "embeddings"));

    let sparse = read("models/shimmer/model.safetensors");
    write("sparse.vocab", &vocab_table("models/shimmer/tokenizer.json", 30_000));
    let offsets: Vec<u32> = tensor(&sparse, "embeddings.indptr")
        .as_chunks::<8>()
        .0
        .iter()
        .map(|b| u32::try_from(i64::from_le_bytes(*b)).unwrap())
        .collect();
    let columns = tensor(&sparse, "embeddings.indices").as_chunks::<4>().0;
    let values = tensor(&sparse, "embeddings.data").as_chunks::<4>().0;
    let codes: Vec<u8> = columns.iter().zip(values).flat_map(|(c, v)| [*c, *v]).flatten().collect();
    write("sparse.codes", &codes);
    // Per token: where its row starts, and its own value in that row (the diagonal).
    let mut tokens = Vec::new();
    for (token, row) in offsets.windows(2).enumerate() {
        let own = (row[0]..row[1]).find(|&i| u32::from_le_bytes(columns[i as usize]) as usize == token);
        tokens.extend(row[0].to_le_bytes());
        tokens.extend(own.map_or([0; 4], |i| values[i as usize]));
    }
    tokens.extend(offsets[offsets.len() - 1].to_le_bytes());
    tokens.extend([0; 4]);
    write("sparse.tokens", &tokens);

    println!("cargo::rerun-if-changed=src/search/vocab.rs");
}

fn read(path: &str) -> Vec<u8> {
    println!("cargo::rerun-if-changed={path}");
    fs::read(path).unwrap_or_else(|err| panic!("{path}: {err}; run `mise run fetch-models`"))
}

fn tensor<'a>(file: &'a [u8], name: &str) -> &'a [u8] {
    let (len, rest) = file.split_first_chunk::<8>().unwrap();
    let (header, data) = rest.split_at(usize::try_from(u64::from_le_bytes(*len)).unwrap());
    let header: Value = serde_json::from_slice(header).unwrap();
    let bound = |i: usize| usize::try_from(header[name]["data_offsets"][i].as_u64().unwrap()).unwrap();
    &data[bound(0)..bound(1)]
}

fn vocab_table(path: &str, size: usize) -> Vec<u8> {
    let json: Value = serde_json::from_slice(&read(path)).unwrap();
    let pieces = json["model"]["vocab"].as_object().unwrap();
    assert_eq!(pieces.len(), size, "{path} is not the pinned revision");
    let special: Vec<&str> =
        json["added_tokens"].as_array().unwrap().iter().map(|t| t["content"].as_str().unwrap()).collect();
    let mut slots = vec![vocab::EMPTY; (size * 2).next_power_of_two()];
    let mask = slots.len() - 1;
    // The tokenizer matches the special tokens itself, before it splits words.
    for (piece, id) in pieces.iter().filter(|(piece, _)| !special.contains(&piece.as_str())) {
        let (seed, text) = piece.strip_prefix("##").map_or((vocab::WORD, piece.as_str()), |t| (vocab::CONTINUATION, t));
        assert!(text.len() <= vocab::MAX_PIECE);
        let hash = vocab::finish(text.bytes().fold(seed, vocab::step));
        let id = u64::from(u16::try_from(id.as_u64().unwrap()).unwrap());
        let mut slot = usize::try_from(hash).unwrap() & mask;
        while slots[slot] != vocab::EMPTY {
            assert_ne!(slots[slot] >> 16, hash >> 16, "hash collision in {path}");
            slot = (slot + 1) & mask;
        }
        slots[slot] = hash >> 16 << 16 | id;
    }
    slots.iter().flat_map(|slot| slot.to_le_bytes()).collect()
}
