use super::*;
use crate::search::vector::DIM;

#[test]
fn weights_take_one_byte() {
    assert_eq!((pack(1.0), pack(0.0001), pack(1e9)), (32, 0, 255));
    assert!((unpack(32) - 1.0).abs() < 1e-12 && (unpack(pack(5.0)) / 5.0 - 1.0).abs() < 0.05);
}

#[test]
fn a_segment_gives_back_what_was_written() {
    let list = |n: u32| Lists {
        chunks: (0..n).map(|i| i * 3).collect(),
        weights: (0..n).map(|i| u8::try_from(i).unwrap()).collect(),
        paths: (0..n / 50).map(|i| (i, 1.5)).collect(),
        definers: (0..n / 20).collect(),
    };
    let mut terms: Vec<(String, Lists)> =
        (0..3000).map(|n| (format!("t{}", n * 7919 % 10_007), list(n % 130))).collect();
    terms.push(("é".to_owned(), list(1)));
    terms.sort_by(|a, b| a.0.cmp(&b.0));
    let mut writer = Writer::default();
    for (term, lists) in &terms {
        writer.add(term.as_bytes(), lists).unwrap();
    }
    writer.finish().unwrap();
    let memory = Data::Memory;
    let segment =
        Segment::new(&writer.top, memory(writer.terms), memory(writer.lists), memory(Vec::new()), 1000).unwrap();
    assert!(segment.blocks.len() > 5);
    let (mut cursor, mut at, mut all) = (segment.cursor(0), Vec::new(), Vec::new());
    while cursor.next(&mut at).unwrap() {
        let mut lists = Lists::default();
        cursor.add_to(&at, &mut lists, Some).unwrap();
        all.push((String::from_utf8(at.clone()).unwrap(), lists));
    }
    assert_eq!(all, terms);
    for (term, lists) in &terms {
        assert_eq!(*segment.lists(term).unwrap(), *lists);
    }
    assert!(["", "t", "t99999", "zz", "ё"].iter().all(|term| segment.lists(term).unwrap().is_empty()));
    for start in ["t1", "t99", "é", "x", "t"] {
        let mut found = Vec::new();
        segment.terms_with(start, |term| found.push(term.to_owned())).unwrap();
        let expected: Vec<_> = terms.iter().map(|t| t.0.clone()).filter(|term| term.starts_with(start)).collect();
        assert_eq!(found, expected, "{start}");
    }
}

#[test]
fn an_outline_gives_back_what_was_written() {
    let mut outline = Outline { lines: 300, vector: vec![-1; DIM], ..Outline::default() };
    for (start, end, start_line, end_line, header) in
        [(7, 200, 3, 9, ""), (200, 900, 10, 12, "class Ä {"), (900, 901, 15, 15, "class Ö {")]
    {
        outline.add_chunk(Chunk { start, end, start_line, end_line, header: 0..0 }, header);
    }
    outline.add_definition("Ä", 10, true);
    let mut data = Vec::new();
    outline.write(&mut data).unwrap();
    assert_eq!(Outline::read(&data).unwrap(), outline);
    assert!((0..data.len()).all(|len| Outline::read(&data[..len]).is_err() || len > data.len() - 6));
}

#[test]
fn list_lengths_fit_the_stored_fields() {
    let max = u32::MAX as usize;
    for flag in [true, false] {
        let last = max / 2;
        for n in [last - 1, last] {
            let stored = count_with_flag(n, flag).unwrap();
            assert_eq!(stored as usize / 2, n);
            assert_eq!(stored % 2 == 1, flag);
        }
        assert!(count_with_flag(last + 1, flag).is_err());
    }
    assert_eq!(size(max - 1).unwrap(), u32::MAX - 1);
    assert_eq!(size(max).unwrap(), u32::MAX);
    if let Some(too_large) = max.checked_add(1) {
        assert!(size(too_large).is_err());
    }
}
