#[path = "../../src/search/stem.rs"]
mod stem;
#[path = "../../src/search/words.rs"]
mod words;

fn main() {
    let name = "KK";
    let query = words::stems("kk");
    assert_eq!(words::stems(name), query);
    let letters = |word: &str| word.bytes().fold(0u32, |letters, byte| letters | 1 << (byte & 31));
    let mask = letters(stem::start(&query[0]));
    println!("full stems {query:?}, name mask {:#x}, required {mask:#x}", letters(name));
    assert_ne!(letters(name) & mask, mask);
}
